from datetime import timedelta

from tests.fakes import Call, Fail, Say
from tests.test_pipeline import PASS, SUBMIT, fail_review
from vmp import formats as f
from vmp import models as m
from vmp.clients.uploadpost import Account, ProfileInfo
from vmp.jobs import worker
from vmp.jobs.handlers import HANDLERS
from vmp.video import workspace as ws

NOW = timedelta(seconds=0)


def run_jobs(limit: int = 20) -> int:
    """Run due jobs until none is left."""
    count = 0
    while count < limit and worker.run_once("test", retry_in=NOW):
        count += 1
    return count


def enqueue(db, kind, payload, **kwargs):
    from vmp.jobs import queue

    job = queue.enqueue(db, kind, payload, **kwargs)
    db.commit()
    return job


def slot_payload(profile, minutes=60):
    slot = (m.now() + timedelta(minutes=minutes)).replace(microsecond=0)
    return slot, {"profile_id": str(profile.id), "slot_at": slot.isoformat()}


def test_every_job_kind_the_scheduler_enqueues_has_a_handler():
    assert {
        "schedule_tick",
        "produce_slot",
        "produce_video",
        "check_post_status",
        "poll_metrics",
        "weekly_loop",
        "run_research",
        "build_format",
        "check_health",
    } <= set(HANDLERS)


def test_a_slot_is_produced_and_handed_to_upload_post_with_its_time(db, profile, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    slot, payload = slot_payload(profile)
    enqueue(db, "produce_slot", payload)

    run_jobs(1)

    db.expire_all()
    video = db.query(m.Video).one()
    assert video.status == "scheduled"
    assert video.slot_at == slot and video.format_id == fmt.id and video.is_sample is False
    upload = services.uploadpost.uploads[0]
    assert upload["user"] == "amora_us"
    assert upload["scheduled_at"] == slot
    assert upload["timezone"] == "America/New_York"
    check = db.query(m.Job).filter_by(kind="check_post_status").one()
    assert check.run_at > slot


def test_the_status_check_marks_the_video_published_with_post_ids(db, profile, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    slot, payload = slot_payload(profile, minutes=1)
    enqueue(db, "produce_slot", payload)
    run_jobs(1)
    services.uploadpost.complete("req-1", ["tiktok", "instagram"])
    check = db.query(m.Job).filter_by(kind="check_post_status").one()
    check.run_at = m.now()
    db.commit()

    run_jobs(1)

    db.expire_all()
    assert db.query(m.Video).one().status == "published"
    posts = {p.platform: p for p in db.query(m.Post).all()}
    assert posts["tiktok"].platform_post_id == "tiktok-post-req-1"
    assert posts["instagram"].status == "published"
    assert db.query(m.Job).filter_by(kind="check_post_status", status="queued").count() == 0


def test_a_post_that_is_still_pending_is_checked_again_later(db, profile, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    _, payload = slot_payload(profile, minutes=1)
    enqueue(db, "produce_slot", payload)
    run_jobs(1)
    first = db.query(m.Job).filter_by(kind="check_post_status").one()
    first.run_at = m.now()
    db.commit()

    run_jobs(1)

    queued = db.query(m.Job).filter_by(kind="check_post_status", status="queued").one()
    assert queued.run_at > m.now()
    assert queued.payload["n"] == 1


def test_a_failing_slot_is_retried_then_skipped_and_the_next_slot_still_runs(
    db, profile, fmt, services
):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", fail_review("Text is cut off"))
    services.runner.on("video_fix", [Call("decide", {"action": "regenerate"})])
    _, payload = slot_payload(profile)
    job = enqueue(db, "produce_slot", payload, max_attempts=2)

    # Two reviews failed inside the pipeline: that is the retry. The job does not start over.
    assert run_jobs() == 1
    assert len(services.runner.requests_for("reviewer")) == 2

    db.expire_all()
    video = db.query(m.Video).one()
    assert video.status == "skipped"
    assert db.get(m.Job, job.id).status == "done"
    assert services.uploadpost.uploads == []
    notice = db.query(m.Notification).filter_by(kind="slot_skipped").one()
    assert "skipped" in notice.title

    services.runner.scripts["reviewer"] = [PASS]
    _, later = slot_payload(profile, minutes=180)
    enqueue(db, "produce_slot", later)
    run_jobs(1)
    db.expire_all()
    assert {v.status for v in db.query(m.Video).all()} == {"skipped", "scheduled"}


def test_a_service_outage_is_retried_and_then_succeeds(db, profile, fmt, services):
    from vmp.clients.elevenlabs import ElevenLabsError

    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    services.tts.error = ElevenLabsError("Service unavailable", 503)
    _, payload = slot_payload(profile)
    enqueue(db, "produce_slot", payload, max_attempts=3)
    run_jobs(1)
    assert db.query(m.Job).filter_by(kind="produce_slot").one().status == "queued"

    services.tts.error = None
    run_jobs(1)

    db.expire_all()
    assert db.query(m.Video).one().status == "scheduled"
    assert len(services.uploadpost.uploads) == 1


def test_a_slot_that_already_passed_is_not_posted_late(db, profile, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    _, payload = slot_payload(profile, minutes=-120)
    enqueue(db, "produce_slot", payload)
    run_jobs(1)
    assert db.query(m.Video).count() == 0
    assert services.uploadpost.uploads == []


def test_a_video_finished_just_after_its_slot_is_published_at_once(db, profile, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    _, payload = slot_payload(profile, minutes=-2)
    enqueue(db, "produce_slot", payload)
    run_jobs(1)
    assert services.uploadpost.uploads[0]["scheduled_at"] is None


def test_a_paused_profile_or_format_produces_nothing(db, profile, fmt, services):
    profile.paused = True
    db.commit()
    _, payload = slot_payload(profile)
    enqueue(db, "produce_slot", payload)
    run_jobs(1)
    assert db.query(m.Video).count() == 0

    profile.paused = False
    fmt.paused = True
    db.commit()
    _, payload = slot_payload(profile, minutes=90)
    enqueue(db, "produce_slot", payload)
    run_jobs(1)
    assert db.query(m.Video).count() == 0


def test_running_a_slot_job_again_does_not_post_twice(db, profile, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    _, payload = slot_payload(profile)
    enqueue(db, "produce_slot", payload)
    enqueue(db, "produce_slot", payload)
    run_jobs(2)
    assert len(services.uploadpost.uploads) == 1
    assert db.query(m.Video).count() == 1


def test_a_sample_video_is_produced_but_never_posted(db, profile, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    video = m.Video(
        project_id=fmt.project_id, profile_id=profile.id, format_id=fmt.id, is_sample=True
    )
    db.add(video)
    db.commit()
    enqueue(db, "produce_video", {"video_id": str(video.id)})
    run_jobs(1)
    db.expire_all()
    assert db.get(m.Video, video.id).status == "reviewed"
    assert services.uploadpost.uploads == []


def test_the_tick_job_enqueues_work_and_the_next_tick(db, profile, fmt, services):
    enqueue(db, "schedule_tick", {})
    run_jobs(1)
    kinds = {j.kind for j in db.query(m.Job).filter_by(status="queued").all()}
    assert {"schedule_tick", "poll_metrics", "check_health"} <= kinds


def test_the_metrics_job_stores_snapshots(db, profile, fmt, services):
    video = m.Video(
        project_id=fmt.project_id, profile_id=profile.id, format_id=fmt.id, status="published"
    )
    db.add(video)
    db.flush()
    db.add(
        m.Post(
            project_id=fmt.project_id,
            profile_id=profile.id,
            video_id=video.id,
            platform="tiktok",
            request_id="req-9",
            status="published",
            published_at=m.now(),
        )
    )
    db.commit()
    services.uploadpost.analytics[("req-9", "tiktok")] = {"views": 77}
    enqueue(db, "poll_metrics", {"profile_id": str(profile.id)})
    run_jobs(1)
    assert db.query(m.MetricSnapshot).one().views == 77


# --- health ---------------------------------------------------------------------------


def test_health_raises_one_notice_per_problem_and_clears_it(
    db, profile, services, settings, monkeypatch
):
    monkeypatch.setattr(settings, "anthropic_api_key", "key")
    services.uploadpost.profiles["amora_us"] = ProfileInfo(
        "amora_us", {"tiktok": Account("amora.app", reauth_required=True)}
    )
    for _ in range(2):
        enqueue(db, "check_health", {})
        run_jobs(1)

    notices = db.query(m.Notification).all()
    assert len(notices) == 1
    assert "instagram" in notices[0].body and "tiktok" in notices[0].body
    assert notices[0].profile_id == profile.id

    services.uploadpost.profiles["amora_us"] = ProfileInfo(
        "amora_us", {"tiktok": Account("a"), "instagram": Account("b")}
    )
    enqueue(db, "check_health", {})
    run_jobs(1)
    db.expire_all()
    assert db.query(m.Notification).one().resolved_at is not None


def test_health_reports_a_missing_claude_login_and_an_unknown_username(
    db, profile, services, settings, monkeypatch
):
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(settings, "claude_code_oauth_token", "")
    monkeypatch.setattr(settings, "claude_use_local_login", False)
    services.uploadpost.profiles.clear()
    enqueue(db, "check_health", {})
    run_jobs(1)
    kinds = {n.kind for n in db.query(m.Notification).all()}
    assert kinds == {"claude_not_configured", "upload_post_profile_missing"}


# --- research and building a format ----------------------------------------------------


def test_saving_the_project_profile_starts_competitor_research_once(db, project, services):
    import asyncio

    from vmp.agents.roles import Scope, build_request
    from vmp.agents.runner import run_tool

    request = build_request(db, "intake", Scope(project.id), "hi")
    db.commit()
    for _ in range(2):
        asyncio.run(run_tool(request, "save_project_profile", {"profile": {"summary": "An app"}}))
    services.runner.on("competitor", [Say("Researched.")])

    assert db.query(m.Job).filter_by(kind="run_research").count() == 1
    run_jobs(1)
    assert len(services.runner.requests_for("competitor")) == 1


HOOKS = [Call("save_hooks", {"hooks": [{"text": "Stop texting like this"}, {"text": "Hook two"}]})]
TEMPLATE = [Call("save_template_version", {"note": "First build"}), Say("Built.")]


def candidate(db, profile) -> m.Format:
    fmt = f.create_format(db, profile, name="POV skits", description="Skits", status="candidate")
    f.start_build(db, fmt)
    db.commit()
    return fmt


def test_building_a_format_ends_with_samples_waiting_for_approval(db, profile, services, settings):
    fmt = candidate(db, profile)
    services.runner.on("hook_research", HOOKS).on("video", TEMPLATE)
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)

    run_jobs(1)

    db.expire_all()
    fmt = db.get(m.Format, fmt.id)
    assert fmt.status == "awaiting_approval"
    assert fmt.current_template_version is not None
    assert (ws.template_dir(fmt) / "index.tsx").is_file()
    assert db.query(m.Hook).filter_by(format_id=fmt.id).count() == 2
    samples = db.query(m.Video).filter_by(format_id=fmt.id).all()
    assert len(samples) == settings.sample_videos_per_format
    assert all(v.is_sample and v.status == "reviewed" for v in samples)
    assert services.uploadpost.uploads == []
    notice = db.query(m.Notification).filter_by(kind="format_ready").one()
    assert "POV skits" in notice.title


def test_a_build_that_fails_midway_returns_the_format_to_candidate(db, profile, services):
    fmt = candidate(db, profile)
    services.runner.on("hook_research", HOOKS).on("video", [Fail("overloaded")])

    run_jobs(1)

    db.expire_all()
    assert db.get(m.Format, fmt.id).status == "candidate"
    assert db.query(m.Notification).filter_by(kind="format_build_failed").count() == 1
    assert db.query(m.Job).filter_by(kind="build_format").one().status == "done"


def test_a_build_whose_template_does_not_render_fails(db, profile, services):
    fmt = candidate(db, profile)
    services.runner.on("hook_research", HOOKS).on("video", TEMPLATE)
    services.renderer.fail_times = 5

    run_jobs(1)

    db.expire_all()
    assert db.get(m.Format, fmt.id).status == "candidate"
    assert len(services.runner.requests_for("video")) == 2


def test_a_format_that_is_no_longer_building_is_left_alone(db, profile, services):
    fmt = candidate(db, profile)
    f.reject(db, fmt)
    db.commit()
    run_jobs(1)
    assert services.runner.requests == []


def test_the_weekly_job_runs_the_weekly_loop(db, profile, fmt, services):
    enqueue(db, "weekly_loop", {"profile_id": str(profile.id), "week_start": "2026-11-30"})
    run_jobs(1)
    assert db.query(m.WeeklyReport).count() == 1


# --- the video agent hears how its samples ended -----------------------------------


def order_sample(db, fmt, **payload):
    video = m.Video(
        project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id, is_sample=True
    )
    db.add(video)
    db.flush()
    job = enqueue(db, "produce_video", {"video_id": str(video.id), **payload})
    return video, job


def tool_names(request):
    return [t.name for t in request.tools]


def test_the_video_agent_is_told_when_its_sample_passed(db, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    services.runner.on("video_followup", [Say("It looks right: the end card shows the link.")])
    video, _ = order_sample(db, fmt, chain=0)

    run_jobs()

    [turn] = services.runner.requests_for("video_followup")
    assert str(video.id) in turn.prompt
    assert "passed" in turn.prompt
    assert "get_video" in tool_names(turn)
    assert "produce_sample" not in tool_names(turn)
    # The owner finds the agent's verdict in the format's chat.
    from vmp.agents import chat

    session = chat.get_or_create_session(
        db, "video", project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id
    )
    assert chat.list_messages(db, session.id)[-1].content.startswith("It looks right")


def test_after_a_failed_sample_the_agent_may_fix_and_order_another(db, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", fail_review("The link is missing"))
    services.runner.on("video_fix", [Call("decide", {"action": "fix"})])
    services.runner.on("video_followup", [Call("produce_sample", {})], [Say("Waiting.")])
    video, _ = order_sample(db, fmt, chain=0)

    run_jobs(1)

    turn = services.runner.requests_for("video_followup")[0]
    assert "The link is missing" in turn.prompt
    assert "failed" in turn.prompt
    db.expire_all()
    again = db.query(m.Video).filter(m.Video.id != video.id).one()
    job = db.query(m.Job).filter_by(kind="produce_video", status="queued").one()
    assert job.payload == {"video_id": str(again.id), "chain": 1}


def test_the_agent_stops_ordering_samples_after_two_of_its_own(db, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", fail_review("The link is missing"))
    services.runner.on("video_fix", [Call("decide", {"action": "fix"})])
    services.runner.on("video_followup", [Say("Two more samples failed. Over to you.")])
    order_sample(db, fmt, chain=2)

    run_jobs()

    [turn] = services.runner.requests_for("video_followup")
    assert "produce_sample" not in tool_names(turn)
    assert "owner" in turn.prompt
    assert db.query(m.Video).count() == 1


def test_a_sample_the_owner_ordered_is_not_followed_up(db, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    order_sample(db, fmt)

    run_jobs()

    assert services.runner.requests_for("video_followup") == []


def test_a_follow_up_that_breaks_does_not_fail_the_sample(db, fmt, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    services.runner.on("video_followup", [Fail("the model is down")])
    video, job = order_sample(db, fmt, chain=0)

    run_jobs()

    db.expire_all()
    assert db.get(m.Video, video.id).status == "reviewed"
    assert db.get(m.Job, job.id).status == "done"
