import json

import pytest

from tests.fakes import make_test_video
from vmp import formats as f
from vmp import models as m
from vmp.agents.roles import ROLES, Scope, build_request
from vmp.agents.runner import run_tool
from vmp.clients.elevenlabs import ElevenLabsError
from vmp.video import media
from vmp.video import workspace as ws

pytestmark = pytest.mark.anyio


async def call(db, role: str, scope: Scope, tool: str, args: dict) -> tuple[bool, str]:
    request = build_request(db, role, scope, "hello")
    db.commit()
    result = await run_tool(request, tool, args)
    db.expire_all()
    return result


def test_every_agent_of_the_plan_has_a_role_at_the_right_level():
    levels = {name: role.level for name, role in ROLES.items()}
    assert levels == {
        "intake": "project",
        "competitor": "project",
        "format_research": "profile",
        "analytics": "profile",
        "hook_research": "format",
        "video": "format",
    }


async def test_findings_are_saved_with_category_scope_and_sources(db, project, profile, services):
    scope = Scope(project.id)
    is_error, _ = await call(
        db,
        "competitor",
        scope,
        "save_finding",
        {
            "category": "competitor_account",
            "title": "@datecoach posts daily story videos",
            "body": "Top videos open with a question.",
            "sources": ["https://www.tiktok.com/@datecoach"],
            "data": {"followers": 120000},
        },
    )
    assert is_error is False
    finding = db.query(m.Finding).one()
    assert finding.agent_role == "competitor"
    assert finding.category == "competitor_account"
    assert finding.project_id == project.id and finding.profile_id is None
    assert finding.sources == ["https://www.tiktok.com/@datecoach"]
    assert finding.data == {"followers": 120000}


async def test_a_finding_needs_a_category_and_a_title(db, project, services):
    is_error, text = await call(
        db, "competitor", Scope(project.id), "save_finding", {"category": "", "title": ""}
    )
    assert is_error is True
    assert db.query(m.Finding).count() == 0


async def test_a_profile_agent_sees_project_findings_and_its_own_but_not_a_siblings(
    db, project, profile, services
):
    other = m.Profile(project_id=project.id, upload_post_username="amora_uk")
    db.add(other)
    db.flush()
    db.add_all(
        [
            m.Finding(
                project_id=project.id,
                agent_role="competitor",
                category="competitor",
                title="Project wide",
            ),
            m.Finding(
                project_id=project.id,
                profile_id=profile.id,
                agent_role="format_research",
                category="format_idea",
                title="Mine",
            ),
            m.Finding(
                project_id=project.id,
                profile_id=other.id,
                agent_role="format_research",
                category="format_idea",
                title="Theirs",
            ),
        ]
    )
    db.commit()

    _, text = await call(db, "format_research", Scope(project.id, profile.id), "list_findings", {})
    titles = {item["title"] for item in json.loads(text)}
    assert titles == {"Project wide", "Mine"}

    _, text = await call(
        db,
        "format_research",
        Scope(project.id, profile.id),
        "list_findings",
        {"category": "format_idea"},
    )
    assert [item["title"] for item in json.loads(text)] == ["Mine"]


async def test_scraping_returns_videos_as_json(db, project, services):
    services.scraper.videos = [{"platform": "tiktok", "id": "1", "views": 5000, "caption": "hi"}]
    is_error, text = await call(
        db,
        "competitor",
        Scope(project.id),
        "scrape_account",
        {"platform": "tiktok", "handle": "@coach", "limit": 5},
    )
    assert is_error is False
    assert json.loads(text)[0]["views"] == 5000
    assert services.scraper.calls == [("account", "tiktok", "@coach", 5)]


async def test_scraping_without_a_token_tells_the_agent_to_use_web_search(db, project, services):
    services.scraper.configured = False
    is_error, text = await call(
        db,
        "competitor",
        Scope(project.id),
        "scrape_hashtag",
        {"platform": "tiktok", "hashtag": "dating"},
    )
    assert is_error is True
    assert "not configured" in text
    assert "web search" in text


async def test_an_empty_scrape_says_so(db, project, services):
    is_error, text = await call(
        db,
        "competitor",
        Scope(project.id),
        "scrape_account",
        {"platform": "tiktok", "handle": "nobody"},
    )
    assert is_error is False
    assert "No videos" in text


async def test_analyze_video_writes_frames_into_the_agents_folder(
    db, project, services, monkeypatch, tmp_dir
):
    source = make_test_video(tmp_dir / "source.mp4", seconds=6)

    def fake_fetch(url, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        return target

    monkeypatch.setattr(media, "fetch_video", fake_fetch)
    request = build_request(db, "competitor", Scope(project.id), "hello")
    is_error, text = await run_tool(
        request,
        "analyze_video",
        {"url": "https://www.tiktok.com/@coach/video/7400", "caption": "3 texts"},
    )

    assert is_error is False, text
    result = json.loads(text)
    assert result["caption"] == "3 texts"
    assert result["duration_seconds"] == pytest.approx(6, abs=0.5)
    assert len(result["frames"]) == 6
    assert request.cwd is not None
    for frame in result["frames"]:
        path = request.cwd / frame
        assert path.is_file()
        assert ws.project_research_dir(project.id) in path.parents


async def test_a_video_that_cannot_be_downloaded_is_an_error_result(
    db, project, services, monkeypatch
):
    def broken(url, target):
        raise media.MediaError("download failed: 403")

    monkeypatch.setattr(media, "fetch_video", broken)
    is_error, text = await call(
        db, "competitor", Scope(project.id), "analyze_video", {"url": "https://x.example/v.mp4"}
    )
    assert is_error is True
    assert "403" in text


async def test_list_project_formats_shows_other_profiles_names_and_statuses_only(
    db, project, profile, services
):
    other = m.Profile(project_id=project.id, upload_post_username="amora_uk", name="Amora UK")
    db.add(other)
    db.flush()
    f.create_format(db, other, name="Texting mistakes", description="Secret details")
    f.create_format(db, profile, name="Mine")
    db.commit()

    _, text = await call(
        db, "format_research", Scope(project.id, profile.id), "list_project_formats", {}
    )
    result = json.loads(text)
    assert result["other_profiles"] == [{"name": "Texting mistakes", "status": "building"}]
    assert [x["name"] for x in result["this_profile"]] == ["Mine"]
    assert "Secret details" not in text


async def test_propose_format_creates_a_candidate_on_that_profile(db, project, profile, services):
    is_error, text = await call(
        db,
        "format_research",
        Scope(project.id, profile.id),
        "propose_format",
        {
            "name": "POV skits",
            "description": "A two-line skit acted by text bubbles.",
            "cta_style": "end_card",
            "structure": ["hook", "skit", "twist", "call to action"],
            "examples": ["https://www.tiktok.com/@a/video/1"],
            "why": "Top competitor videos use it.",
        },
    )
    assert is_error is False, text
    fmt = db.query(m.Format).one()
    assert fmt.status == "candidate"
    assert fmt.profile_id == profile.id
    assert fmt.cta_style == "end_card"
    assert fmt.definition["examples"] == ["https://www.tiktok.com/@a/video/1"]
    assert fmt.definition["structure"][0] == "hook"
    assert str(fmt.id) in text


async def test_a_format_that_was_already_tried_is_not_proposed_again(
    db, project, profile, services
):
    rejected = f.create_format(db, profile, name="POV skits", status="candidate")
    f.reject(db, rejected)
    db.commit()
    is_error, text = await call(
        db,
        "format_research",
        Scope(project.id, profile.id),
        "propose_format",
        {"name": "pov skits", "description": "again"},
    )
    assert is_error is True
    assert "rejected" in text
    assert db.query(m.Format).count() == 1


async def test_hooks_are_saved_once_and_listed(db, project, profile, fmt, services):
    scope = Scope(project.id, profile.id, fmt.id)
    is_error, _ = await call(
        db,
        "hook_research",
        scope,
        "save_hooks",
        {
            "hooks": [
                {"text": "Stop texting like this"},
                {"text": "stop texting like this "},
                {"text": "Nobody tells you this about first dates", "notes": "curiosity"},
            ]
        },
    )
    assert is_error is False
    hooks = db.query(m.Hook).order_by(m.Hook.created_at).all()
    assert [h.text for h in hooks] == [
        "Stop texting like this",
        "Nobody tells you this about first dates",
    ]
    assert {h.source for h in hooks} == {"hook_research"}
    assert all(h.status == "active" and h.format_id == fmt.id for h in hooks)

    _, text = await call(db, "hook_research", scope, "list_hooks", {})
    assert len(json.loads(text)) == 2


async def test_a_hook_can_be_retired(db, project, profile, fmt, services):
    hook = m.Hook(project_id=project.id, profile_id=profile.id, format_id=fmt.id, text="Old")
    db.add(hook)
    db.commit()
    scope = Scope(project.id, profile.id, fmt.id)
    is_error, _ = await call(db, "hook_research", scope, "retire_hook", {"hook_id": str(hook.id)})
    assert is_error is False
    assert db.get(m.Hook, hook.id).status == "retired"


async def test_the_video_agent_works_in_the_formats_template_folder(db, project, profile, services):
    fmt = f.create_format(db, profile, name="Story")
    db.commit()
    request = build_request(db, "video", Scope(project.id, profile.id, fmt.id), "hello")
    assert request.cwd == ws.template_dir(fmt)
    assert request.allowed_roots == [ws.template_dir(fmt), ws.format_dir(fmt) / "preview"]
    assert {"Read", "Write", "Edit"} <= set(request.builtin_tools)


async def test_the_video_agent_can_preview_and_save_a_template_version(
    db, project, profile, services
):
    fmt = f.create_format(db, profile, name="Story")
    db.commit()
    scope = Scope(project.id, profile.id, fmt.id)

    is_error, text = await call(db, "video", scope, "render_preview", {"at_seconds": [1, 3]})
    assert is_error is False, text
    stills = json.loads(text)["frames"]
    assert len(stills) == 2
    assert all((ws.template_dir(fmt) / name).resolve().is_file() for name in stills)
    assert services.renderer.calls[0]["frame"] == 30

    (ws.template_dir(fmt) / "index.tsx").write_text("// changed", encoding="utf-8")
    is_error, text = await call(
        db, "video", scope, "save_template_version", {"note": "Bigger captions"}
    )
    assert is_error is False
    assert db.get(m.Format, fmt.id).current_template_version == 2
    assert "2" in text


async def test_a_preview_that_does_not_compile_returns_the_error(db, project, profile, services):
    fmt = f.create_format(db, profile, name="Story")
    db.commit()
    services.renderer.fail_times = 1
    is_error, text = await call(
        db, "video", Scope(project.id, profile.id, fmt.id), "render_preview", {}
    )
    assert is_error is True
    assert "Missing" in text


async def test_the_video_agent_can_order_a_sample_video(db, project, profile, services):
    fmt = f.create_format(db, profile, name="Story")
    db.commit()
    is_error, text = await call(
        db, "video", Scope(project.id, profile.id, fmt.id), "produce_sample", {}
    )
    assert is_error is False
    video = db.query(m.Video).one()
    assert video.is_sample is True and video.format_id == fmt.id
    job = db.query(m.Job).filter_by(kind="produce_video").one()
    assert job.payload == {"video_id": str(video.id), "chain": 0}


async def test_the_analytics_agent_adds_hooks_to_a_format_of_its_profile_only(
    db, project, profile, fmt, services
):
    other = m.Profile(project_id=project.id, upload_post_username="amora_uk")
    db.add(other)
    db.flush()
    theirs = m.Format(project_id=project.id, profile_id=other.id, name="Theirs", status="live")
    db.add(theirs)
    db.commit()
    scope = Scope(project.id, profile.id)

    is_error, _ = await call(
        db,
        "analytics",
        scope,
        "save_hooks",
        {"format_id": str(fmt.id), "hooks": [{"text": "A new winner"}]},
    )
    assert is_error is False
    hook = db.query(m.Hook).one()
    assert hook.source == "analytics" and hook.status == "active"

    is_error, _ = await call(
        db,
        "analytics",
        scope,
        "save_hooks",
        {"format_id": str(theirs.id), "hooks": [{"text": "Not allowed"}]},
    )
    assert is_error is True
    assert db.query(m.Hook).count() == 1


async def test_the_video_agent_gets_the_kit_reference_next_to_its_template(
    db, project, profile, services
):
    fmt = f.create_format(db, profile, name="Story")
    db.commit()
    request = build_request(db, "video", Scope(project.id, profile.id, fmt.id), "hello")
    assert (ws.format_dir(fmt) / "preview" / "KIT.md").is_file()
    assert "../preview/KIT.md" in request.system_prompt


async def test_analyze_video_returns_the_transcript_of_what_is_said(
    db, project, services, monkeypatch, tmp_dir
):
    source = make_test_video(tmp_dir / "source.mp4", seconds=4)

    def fake_fetch(url, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        return target

    monkeypatch.setattr(media, "fetch_video", fake_fetch)
    request = build_request(db, "competitor", Scope(project.id), "hello")
    _, text = await run_tool(request, "analyze_video", {"url": "https://x.example/v.mp4"})
    assert json.loads(text)["transcript"] == "Words spoken in the video."

    services.tts.error = ElevenLabsError("quota", 401)
    is_error, text = await run_tool(request, "analyze_video", {"url": "https://x.example/v.mp4"})
    assert is_error is False
    assert json.loads(text)["transcript"] == ""
    assert len(json.loads(text)["frames"]) == 6
