"""The API for profiles, formats, hooks, videos, findings, reports and approvals."""

from datetime import timedelta

import pytest

from tests.test_analytics import WEEK, live_format, published
from vmp import models as m
from vmp.clients.uploadpost import Account, ProfileInfo
from vmp.video import workspace as ws


@pytest.fixture
def pid(client, services) -> str:
    return client.post("/api/projects", json={"name": "Amora"}).json()["id"]


def make_profile(client, pid, username="amora_us", **extra) -> dict:
    response = client.post(
        f"/api/projects/{pid}/profiles",
        json={"upload_post_username": username, "country": "US", **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()


def make_format(client, profile_id, name="Story", **extra) -> dict:
    response = client.post(f"/api/profiles/{profile_id}/formats", json={"name": name, **extra})
    assert response.status_code == 201, response.text
    return response.json()


# --- profiles -------------------------------------------------------------------------


def test_a_profile_is_created_from_an_existing_upload_post_username(client, pid, services):
    profile = make_profile(client, pid, name="Amora US", posts_per_day=2)
    assert profile["upload_post_username"] == "amora_us"
    assert profile["timezone"] == "America/New_York"
    assert profile["post_times"] == ["12:00", "19:00"]
    assert profile["platforms"] == ["instagram", "tiktok"]
    assert profile["paused"] is False
    assert client.get(f"/api/projects/{pid}/profiles").json()[0]["id"] == profile["id"]


def test_an_unknown_upload_post_username_is_refused(client, pid, services):
    response = client.post(f"/api/projects/{pid}/profiles", json={"upload_post_username": "nobody"})
    assert response.status_code == 422
    assert "nobody" in response.json()["detail"]


def test_a_username_cannot_be_used_by_two_profiles(client, pid, services):
    make_profile(client, pid)
    response = client.post(
        f"/api/projects/{pid}/profiles", json={"upload_post_username": "amora_us"}
    )
    assert response.status_code == 409


def test_only_connected_platforms_are_used(client, pid, services):
    services.uploadpost.profiles["amora_uk"] = ProfileInfo(
        "amora_uk", {"tiktok": Account("amora.uk")}
    )
    profile = make_profile(client, pid, "amora_uk", country="GB")
    assert profile["platforms"] == ["tiktok"]
    assert profile["timezone"] == "Europe/London"


def test_account_status_shows_what_needs_attention(client, pid, services):
    profile = make_profile(client, pid)
    services.uploadpost.profiles["amora_us"] = ProfileInfo(
        "amora_us", {"tiktok": Account("amora.app", reauth_required=True)}
    )
    status = client.get(f"/api/profiles/{profile['id']}/accounts").json()
    assert status["accounts"] == [
        {"platform": "instagram", "handle": "", "connected": False, "reauth_required": False},
        {"platform": "tiktok", "handle": "amora.app", "connected": True, "reauth_required": True},
    ]
    assert status["ok"] is False


def test_a_profile_can_be_edited_paused_and_resumed(client, pid, services):
    profile = make_profile(client, pid)
    url = f"/api/profiles/{profile['id']}"
    patched = client.patch(url, json={"post_times": ["09:30"], "voice_id": "voice-1"}).json()
    assert patched["post_times"] == ["09:30"] and patched["voice_id"] == "voice-1"
    assert client.patch(url, json={"post_times": ["25:99"]}).status_code == 422
    assert client.post(f"{url}/pause").json()["paused"] is True
    assert client.post(f"{url}/resume").json()["paused"] is False


def test_another_workspaces_profile_is_not_found(client, db, services):
    other = m.Workspace(name="Other")
    db.add(other)
    db.flush()
    project = m.Project(workspace_id=other.id, name="Theirs")
    db.add(project)
    db.flush()
    profile = m.Profile(project_id=project.id, upload_post_username="theirs")
    db.add(profile)
    db.commit()
    assert client.get(f"/api/profiles/{profile.id}").status_code == 404
    assert client.get(f"/api/profiles/{profile.id}/formats").status_code == 404


def test_the_schedule_lists_upcoming_slots_with_their_formats(client, pid, services, db):
    profile = make_profile(client, pid, posts_per_day=2)
    fmt = make_format(client, profile["id"])
    client.post(f"/api/formats/{fmt['id']}/approve")
    schedule = client.get(f"/api/profiles/{profile['id']}/schedule?days=2").json()
    assert len(schedule["upcoming"]) == 4
    first = schedule["upcoming"][0]
    assert first["format_name"] == "Story"
    assert first["local_time"][11:16] in ("12:00", "19:00")
    assert first["video_id"] is None and first["status"] == "planned"


def test_voices_are_listed(client, services):
    assert client.get("/api/voices").json()[0]["name"] == "Rachel"


# --- formats --------------------------------------------------------------------------


def test_a_format_is_created_approved_paused_and_retired(client, pid, services):
    profile = make_profile(client, pid)
    fmt = make_format(client, profile["id"], description="A story", cta_style="end_card")
    assert fmt["status"] == "building" and fmt["current_template_version"] == 1
    url = f"/api/formats/{fmt['id']}"

    assert client.post(f"{url}/approve").json()["status"] == "live"
    assert client.post(f"{url}/pause").json()["paused"] is True
    assert client.post(f"{url}/resume").json()["paused"] is False
    assert client.patch(url, json={"description": "Better"}).json()["description"] == "Better"
    assert client.post(f"{url}/retire").json()["status"] == "retired"
    listed = client.get(f"/api/profiles/{profile['id']}/formats").json()
    assert [f["status"] for f in listed] == ["retired"]


def test_going_live_is_refused_when_the_profile_is_full(client, pid, services):
    profile = make_profile(client, pid)
    for name in ("A", "B"):
        fmt = make_format(client, profile["id"], name)
        assert client.post(f"/api/formats/{fmt['id']}/approve").status_code == 200
    third = make_format(client, profile["id"], "C")
    response = client.post(f"/api/formats/{third['id']}/approve")
    assert response.status_code == 409
    assert "2 live formats" in response.json()["detail"]


def test_approving_a_proposal_starts_its_build_and_rejecting_keeps_the_record(
    client, pid, services, db
):
    profile = make_profile(client, pid)
    ids = []
    for name in ("Idea one", "Idea two"):
        fmt = m.Format(project_id=pid, profile_id=profile["id"], name=name, status="candidate")
        db.add(fmt)
        db.flush()
        ids.append(str(fmt.id))
    db.commit()

    built = client.post(f"/api/formats/{ids[0]}/build").json()
    assert built["status"] == "building"
    assert db.query(m.Job).filter_by(kind="build_format").one().payload == {"format_id": ids[0]}

    assert client.post(f"/api/formats/{ids[1]}/reject").json()["status"] == "rejected"
    assert client.get(f"/api/formats/{ids[1]}").status_code == 200


def test_template_versions_are_listed_and_restored(client, pid, services, db):
    profile = make_profile(client, pid)
    fmt = make_format(client, profile["id"])
    row = db.get(m.Format, fmt["id"])
    (ws.template_dir(row) / "index.tsx").write_text("// v2", encoding="utf-8")
    ws.save_version(db, row, "Second")
    db.commit()

    versions = client.get(f"/api/formats/{fmt['id']}/versions").json()
    assert [(v["number"], v["note"], v["current"]) for v in versions] == [
        (2, "Second", True),
        (1, "Starter template", False),
    ]
    restored = client.post(f"/api/formats/{fmt['id']}/versions/1/restore").json()
    assert restored["current_template_version"] == 1
    assert "// v2" not in (ws.template_dir(row) / "index.tsx").read_text(encoding="utf-8")
    assert client.post(f"/api/formats/{fmt['id']}/versions/9/restore").status_code == 404


# --- hooks ----------------------------------------------------------------------------


def test_hooks_are_added_edited_retired_and_deleted(client, pid, services):
    profile = make_profile(client, pid)
    fmt = make_format(client, profile["id"])
    url = f"/api/formats/{fmt['id']}/hooks"
    hook = client.post(url, json={"text": "Stop texting like this"}).json()
    assert hook["source"] == "manual" and hook["status"] == "active"
    assert client.post(url, json={"text": "  "}).status_code == 422

    edited = client.patch(f"/api/hooks/{hook['id']}", json={"status": "retired"}).json()
    assert edited["status"] == "retired"
    assert len(client.get(url).json()) == 1
    assert client.delete(f"/api/hooks/{hook['id']}").status_code == 204
    assert client.get(url).json() == []


# --- videos ---------------------------------------------------------------------------


def test_a_sample_video_is_ordered_and_listed(client, pid, services, db):
    profile = make_profile(client, pid)
    fmt = make_format(client, profile["id"])
    video = client.post(f"/api/formats/{fmt['id']}/videos/sample").json()
    assert video["is_sample"] is True and video["status"] == "planned"
    assert db.query(m.Job).filter_by(kind="produce_video").count() == 1
    assert [v["id"] for v in client.get(f"/api/formats/{fmt['id']}/videos").json()] == [video["id"]]
    assert client.get(f"/api/profiles/{profile['id']}/videos").json()[0]["id"] == video["id"]


def test_a_video_shows_its_file_posts_and_numbers(client, pid, services, db):
    profile = make_profile(client, pid)
    row = db.get(m.Profile, profile["id"])
    fmt = live_format(db, row, "Story")
    video = published(db, fmt, views=1200, ig_views=300, completion=0.4)
    video.storage_key = f"projects/{pid}/videos/{video.id}.mp4"
    db.commit()
    services.storage.save(video.storage_key, b"mp4-bytes", "video/mp4")

    body = client.get(f"/api/videos/{video.id}").json()

    assert body["status"] == "published"
    assert {p["platform"]: p["views"] for p in body["posts"]} == {"tiktok": 1200, "instagram": 300}
    assert body["views"] == 1500
    assert client.get(body["url"]).content == b"mp4-bytes"


def test_a_reviewed_video_can_be_published_by_hand_once(client, pid, services, db):
    profile = make_profile(client, pid)
    row = db.get(m.Profile, profile["id"])
    fmt = live_format(db, row, "Story")
    video = m.Video(
        project_id=pid,
        profile_id=row.id,
        format_id=fmt.id,
        status="reviewed",
        storage_key="k.mp4",
        caption="Hi",
        is_sample=True,
    )
    db.add(video)
    db.commit()

    first = client.post(f"/api/videos/{video.id}/publish")
    second = client.post(f"/api/videos/{video.id}/publish")

    assert first.status_code == 200 and first.json()["status"] == "scheduled"
    assert second.status_code == 200
    assert len(services.uploadpost.uploads) == 1
    assert db.query(m.Job).filter_by(kind="check_post_status").count() == 1


def test_a_video_that_did_not_pass_review_cannot_be_published(client, pid, services, db):
    profile = make_profile(client, pid)
    row = db.get(m.Profile, profile["id"])
    fmt = live_format(db, row, "Story")
    video = m.Video(project_id=pid, profile_id=row.id, format_id=fmt.id, status="failed")
    db.add(video)
    db.commit()
    assert client.post(f"/api/videos/{video.id}/publish").status_code == 409
    retried = client.post(f"/api/videos/{video.id}/retry")
    assert retried.status_code == 200 and retried.json()["status"] == "planned"
    assert db.query(m.Job).filter_by(kind="produce_video").count() == 1


# --- findings, reports, approvals -----------------------------------------------------


def test_findings_are_listed_by_scope_and_category(client, pid, services, db):
    profile = make_profile(client, pid)
    other = m.Profile(project_id=pid, upload_post_username="amora_uk")
    db.add(other)
    db.flush()
    db.add_all(
        [
            m.Finding(project_id=pid, agent_role="competitor", category="competitor", title="P1"),
            m.Finding(project_id=pid, agent_role="competitor", category="pattern", title="P2"),
            m.Finding(
                project_id=pid,
                profile_id=profile["id"],
                agent_role="format_research",
                category="format_idea",
                title="Mine",
            ),
            m.Finding(
                project_id=pid,
                profile_id=other.id,
                agent_role="format_research",
                category="format_idea",
                title="Theirs",
            ),
        ]
    )
    db.commit()

    project_level = client.get(f"/api/projects/{pid}/findings").json()
    assert {f["title"] for f in project_level} == {"P1", "P2"}
    only = client.get(f"/api/projects/{pid}/findings?category=pattern").json()
    assert [f["title"] for f in only] == ["P2"]
    mine = client.get(f"/api/profiles/{profile['id']}/findings").json()
    assert [f["title"] for f in mine] == ["Mine"]
    assert client.delete(f"/api/findings/{mine[0]['id']}").status_code == 204
    assert client.get(f"/api/profiles/{profile['id']}/findings").json() == []


def test_weekly_reports_and_metrics_are_served(client, pid, services, db):
    profile = make_profile(client, pid)
    row = db.get(m.Profile, profile["id"])
    fmt = live_format(db, row, "Story")
    published(db, fmt, views=1000)
    db.add(
        m.WeeklyReport(
            project_id=pid,
            profile_id=row.id,
            week_start=WEEK,
            rankings={"formats": []},
            decisions=[],
            summary="A quiet week.",
        )
    )
    db.commit()

    reports = client.get(f"/api/profiles/{profile['id']}/reports").json()
    assert reports[0]["summary"] == "A quiet week." and reports[0]["week_start"] == "2026-11-30"
    metrics = client.get(f"/api/profiles/{profile['id']}/metrics?week_start=2026-11-30").json()
    assert metrics["formats"][0]["views_per_video"] == 1000
    per_format = client.get(f"/api/formats/{fmt.id}/metrics").json()
    assert per_format["videos"][0]["views"] == 1000


def test_approvals_list_what_waits_for_the_owner_with_sample_videos(client, pid, services, db):
    profile = make_profile(client, pid)
    waiting = m.Format(
        project_id=pid, profile_id=profile["id"], name="Ready", status="awaiting_approval"
    )
    proposed = m.Format(project_id=pid, profile_id=profile["id"], name="Idea", status="candidate")
    live = m.Format(project_id=pid, profile_id=profile["id"], name="Live", status="live")
    db.add_all([waiting, proposed, live])
    db.flush()
    db.add(
        m.Video(
            project_id=pid,
            profile_id=profile["id"],
            format_id=waiting.id,
            is_sample=True,
            status="reviewed",
            storage_key="s.mp4",
        )
    )
    db.commit()

    approvals = client.get("/api/approvals").json()

    by_name = {a["format"]["name"]: a for a in approvals}
    assert set(by_name) == {"Ready", "Idea"}
    assert len(by_name["Ready"]["samples"]) == 1
    assert by_name["Ready"]["samples"][0]["url"]
    assert by_name["Ready"]["profile_name"] == "amora_us"
    assert by_name["Idea"]["samples"] == []


def test_the_dashboard_summarizes_every_profile(client, pid, services, db):
    profile = make_profile(client, pid)
    fmt = make_format(client, profile["id"])
    client.post(f"/api/formats/{fmt['id']}/approve")
    row = db.get(m.Profile, profile["id"])
    video = m.Video(
        project_id=pid,
        profile_id=row.id,
        format_id=fmt["id"],
        status="scheduled",
        slot_at=m.now() + timedelta(hours=1),
    )
    db.add(video)
    db.commit()

    dashboard = client.get("/api/dashboard").json()

    entry = dashboard["profiles"][0]
    assert entry["project_name"] == "Amora"
    assert entry["live_formats"] == 1
    assert entry["next_slot"] is not None
    assert entry["videos_by_status"] == {"scheduled": 1}
    assert dashboard["approvals_waiting"] == 0


def test_saving_post_times_sets_posts_per_day_to_their_number(client, pid, services):
    profile = make_profile(client, pid, posts_per_day=1)
    url = f"/api/profiles/{profile['id']}"
    patched = client.patch(url, json={"post_times": ["09:00", "19:30"]}).json()
    assert patched["posts_per_day"] == 2
    both = client.patch(url, json={"post_times": ["08:00"], "posts_per_day": 4}).json()
    assert both["post_times"] == ["08:00"] and both["posts_per_day"] == 1


def test_a_profile_takes_youtube_when_upload_post_has_it_connected(client, pid, services):
    services.uploadpost.profiles["yt_only"] = ProfileInfo("yt_only", {"youtube": Account("chan")})
    profile = make_profile(client, pid, username="yt_only")
    assert profile["platforms"] == ["youtube"]

    url = f"/api/profiles/{profile['id']}"
    patched = client.patch(url, json={"platforms": ["youtube", "tiktok", "myspace"]}).json()
    assert patched["platforms"] == ["tiktok", "youtube"]
