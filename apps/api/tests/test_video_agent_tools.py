"""The video agent can see how its format's videos are doing, and act on it."""

import json
from datetime import timedelta

import pytest

from tests.fakes import make_test_video
from vmp import models as m
from vmp.agents.roles import Scope, build_request
from vmp.agents.runner import run_tool
from vmp.jobs import queue
from vmp.video import workspace as ws

pytestmark = pytest.mark.anyio


async def call(db, fmt, tool, args=None):
    request = build_request(db, "video", Scope(fmt.project_id, fmt.profile_id, fmt.id), "hi")
    is_error, text = await run_tool(request, tool, args or {})
    db.expire_all()
    return is_error, text


def add_video(db, fmt, **values):
    video = m.Video(
        project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id, **values
    )
    db.add(video)
    db.commit()
    return video


def add_job(db, video, **values):
    job = queue.enqueue(db, "produce_video", {"video_id": str(video.id)})
    for key, value in values.items():
        setattr(job, key, value)
    db.commit()
    return job


async def listed(db, fmt, **args):
    is_error, text = await call(db, fmt, "list_videos", args)
    assert not is_error, text
    return json.loads(text)


async def test_a_sample_that_is_waiting_says_so(db, fmt, services):
    video = add_video(db, fmt, is_sample=True)
    add_job(db, video)

    body = await listed(db, fmt)

    [row] = body["videos"]
    assert row["id"] == str(video.id)
    assert row["kind"] == "sample"
    assert row["status"] == "planned"
    assert row["job"]["state"] == "queued"
    assert "waiting" in row["now"].lower()


async def test_a_video_in_the_works_says_which_step_it_is_at(db, fmt, services):
    video = add_video(db, fmt, is_sample=True, status="voiced", attempts=1)
    add_job(db, video, status="running", attempts=1, locked_at=m.now())

    [row] = (await listed(db, fmt))["videos"]

    assert row["job"]["state"] == "running"
    assert "render" in row["now"].lower()


async def test_a_video_whose_worker_went_away_is_not_reported_as_running(db, fmt, services):
    video = add_video(db, fmt, is_sample=True, status="voiced", attempts=1)
    add_job(db, video, status="running", attempts=1, locked_at=m.now() - timedelta(minutes=4))

    [row] = (await listed(db, fmt))["videos"]

    assert "interrupted" in row["now"].lower()


async def test_other_jobs_ahead_of_a_waiting_video_are_counted(db, fmt, services):
    first = add_video(db, fmt, is_sample=True, status="voiced")
    add_job(db, first, status="running", locked_at=m.now())
    queue.enqueue(db, "build_format", {"format_id": str(fmt.id)})
    second = add_video(db, fmt, is_sample=True)
    add_job(db, second)

    rows = {row["id"]: row for row in (await listed(db, fmt))["videos"]}

    assert rows[str(second.id)]["job"]["jobs_ahead"] == 2
    assert "2" in rows[str(second.id)]["now"]


async def test_a_failed_video_comes_with_its_error_and_review(db, fmt, services):
    add_video(
        db,
        fmt,
        is_sample=True,
        status="failed",
        attempts=2,
        error="The video did not pass review after 2 attempts: the clock runs backwards",
        review={"passed": False, "problems": ["The clock runs backwards"], "notes": "Fix it."},
    )

    [row] = (await listed(db, fmt))["videos"]

    assert row["status"] == "failed"
    assert "did not pass review" in row["error"]
    assert row["review"] == {
        "passed": False,
        "problems": ["The clock runs backwards"],
        "notes": "Fix it.",
    }


async def test_a_finished_video_says_where_the_owner_watches_it(db, fmt, services):
    video = add_video(
        db, fmt, is_sample=True, status="reviewed", storage_key="x.mp4", review={"passed": True}
    )

    [row] = (await listed(db, fmt))["videos"]

    assert row["now"].lower().startswith("finished")
    assert row["page"] == f"/videos/{video.id}"


async def test_the_list_is_newest_first_and_only_this_formats(db, project, profile, fmt, services):
    other = m.Format(project_id=project.id, profile_id=profile.id, name="Other", status="live")
    db.add(other)
    db.commit()
    add_video(db, other, is_sample=True)
    old = add_video(db, fmt, is_sample=True, created_at=m.now() - timedelta(hours=2))
    new = add_video(db, fmt, slot_at=m.now())

    body = await listed(db, fmt)

    assert [row["id"] for row in body["videos"]] == [str(new.id), str(old.id)]
    assert [row["kind"] for row in body["videos"]] == ["scheduled", "sample"]


async def test_the_list_says_how_the_format_and_its_template_stand(db, fmt, services):
    ws.ensure_template(fmt)
    ws.save_version(db, fmt, "First")
    db.commit()
    (ws.template_dir(fmt) / "index.tsx").write_text("// changed", encoding="utf-8")

    body = await listed(db, fmt)

    assert body["format"]["status"] == "live"
    assert body["format"]["saved_template_version"] == 1
    assert body["format"]["unsaved_changes"] is True


async def test_the_details_of_a_video_include_its_script_and_frames(db, fmt, services):
    video = add_video(
        db,
        fmt,
        is_sample=True,
        status="failed",
        script="She is busy until nine.",
        caption="Win her anyway",
        review={"passed": False, "problems": ["Text is cut off"], "notes": ""},
    )
    make_test_video(ws.video_dir(video) / "out.mp4", seconds=4)

    is_error, text = await call(db, fmt, "get_video", {"video_id": str(video.id)})

    assert not is_error, text
    body = json.loads(text)
    assert body["script"] == "She is busy until nine."
    assert body["caption"] == "Win her anyway"
    assert body["review"]["problems"] == ["Text is cut off"]
    assert len(body["frames"]) == 6
    request = build_request(db, "video", Scope(fmt.project_id, fmt.profile_id, fmt.id), "hi")
    assert request.cwd is not None
    for name in body["frames"]:
        frame = (request.cwd / name).resolve()
        assert frame.is_file()
        assert any(root.resolve() in frame.parents for root in request.allowed_roots)


async def test_frames_can_be_taken_at_chosen_moments(db, fmt, services):
    video = add_video(db, fmt, is_sample=True, status="reviewed")
    make_test_video(ws.video_dir(video) / "out.mp4", seconds=4)

    is_error, text = await call(
        db, fmt, "get_video", {"video_id": str(video.id), "at_seconds": [0.5, 3]}
    )

    assert not is_error, text
    assert len(json.loads(text)["frames"]) == 2


async def test_a_video_without_a_rendered_file_has_no_frames_and_says_so(db, fmt, services):
    video = add_video(db, fmt, is_sample=True, status="planned")

    is_error, text = await call(db, fmt, "get_video", {"video_id": str(video.id)})

    assert not is_error, text
    body = json.loads(text)
    assert body["frames"] == []
    assert "not rendered" in body["frames_note"]


async def test_a_video_of_another_format_cannot_be_looked_at(db, project, profile, fmt, services):
    other = m.Format(project_id=project.id, profile_id=profile.id, name="Other", status="live")
    db.add(other)
    db.commit()
    theirs = add_video(db, other, is_sample=True, script="secret")

    is_error, text = await call(db, fmt, "get_video", {"video_id": str(theirs.id)})

    assert is_error is True
    assert "secret" not in text


async def test_the_template_versions_are_listed_with_the_current_one_marked(db, fmt, services):
    ws.ensure_template(fmt)
    ws.save_version(db, fmt, "First")
    (ws.template_dir(fmt) / "index.tsx").write_text("// second", encoding="utf-8")
    ws.save_version(db, fmt, "Second")
    db.commit()

    is_error, text = await call(db, fmt, "list_template_versions")

    assert not is_error, text
    rows = json.loads(text)
    assert [(r["number"], r["note"], r["current"]) for r in rows] == [
        (2, "Second", True),
        (1, "First", False),
    ]


async def test_an_earlier_template_version_can_be_brought_back(db, fmt, services):
    ws.ensure_template(fmt)
    (ws.template_dir(fmt) / "index.tsx").write_text("// first", encoding="utf-8")
    ws.save_version(db, fmt, "First")
    (ws.template_dir(fmt) / "index.tsx").write_text("// second", encoding="utf-8")
    ws.save_version(db, fmt, "Second")
    db.commit()

    is_error, text = await call(db, fmt, "restore_template_version", {"number": 1})

    assert not is_error, text
    assert (ws.template_dir(fmt) / "index.tsx").read_text(encoding="utf-8") == "// first"
    assert db.get(m.Format, fmt.id).current_template_version == 1


async def test_a_version_that_does_not_exist_cannot_be_brought_back(db, fmt, services):
    is_error, text = await call(db, fmt, "restore_template_version", {"number": 9})
    assert is_error is True
    assert "9" in text


async def test_ordering_a_sample_returns_its_id_and_how_to_follow_it(db, fmt, services):
    is_error, text = await call(db, fmt, "produce_sample")

    assert not is_error, text
    video = db.query(m.Video).one()
    assert str(video.id) in text
    assert "list_videos" in text


async def test_a_second_sample_is_not_ordered_while_one_is_in_the_works(db, fmt, services):
    await call(db, fmt, "produce_sample")

    is_error, text = await call(db, fmt, "produce_sample")

    assert is_error is True
    assert "list_videos" in text
    assert db.query(m.Video).count() == 1


async def test_the_video_agent_is_told_how_its_latest_videos_stand(db, fmt, services):
    add_video(db, fmt, is_sample=True, status="failed", error="The clock runs backwards")

    request = build_request(db, "video", Scope(fmt.project_id, fmt.profile_id, fmt.id), "hi")

    assert "The clock runs backwards" in request.system_prompt
    assert "list_videos" in request.system_prompt


async def test_preview_frames_are_named_as_the_agent_reads_them(db, fmt, services):
    is_error, text = await call(db, fmt, "render_preview", {"at_seconds": [1]})

    assert not is_error, text
    [name] = json.loads(text)["frames"]
    assert name.startswith("../preview/")
    assert (ws.template_dir(fmt) / name).resolve().is_file()


async def test_a_preview_can_use_a_real_videos_script_and_timing(db, fmt, services):
    video = add_video(db, fmt, is_sample=True, status="failed")
    folder = ws.video_dir(video)
    folder.mkdir(parents=True)
    props = {"durationSeconds": 38.0, "script": "Josie is busy until nine.", "hook": "Busy"}
    (folder / "out.props.json").write_text(json.dumps(props), encoding="utf-8")

    is_error, text = await call(
        db,
        fmt,
        "render_preview",
        {"video_id": str(video.id), "at_seconds": [1, 5, 10, 15, 20, 25, 30, 37]},
    )

    assert not is_error, text
    body = json.loads(text)
    assert len(body["frames"]) == 8
    assert "preview-at-37.0s.png" in body["frames"][-1]
    stills = [c for c in services.renderer.calls if "still" in c]
    assert stills[-1]["props"] == props
    assert stills[-1]["frame"] == 37 * 30
    assert stills[-1]["public"] == folder / "public"
    assert stills[-1]["template"] == ws.template_dir(fmt)


async def test_a_preview_of_a_video_that_was_never_rendered_says_so(db, fmt, services):
    video = add_video(db, fmt, is_sample=True)

    is_error, text = await call(db, fmt, "render_preview", {"video_id": str(video.id)})

    assert is_error
    assert "not been rendered" in text


async def test_a_preview_reaches_the_end_card_after_the_voiceover(db, fmt, services):
    video = add_video(db, fmt, is_sample=True, status="failed")
    folder = ws.video_dir(video)
    folder.mkdir(parents=True)
    props = {"durationSeconds": 38.0, "cta": {"style": "end_card", "text": "try-amora.com"}}
    (folder / "out.props.json").write_text(json.dumps(props), encoding="utf-8")

    is_error, text = await call(
        db, fmt, "render_preview", {"video_id": str(video.id), "at_seconds": [40.5, 99]}
    )

    assert not is_error, text
    body = json.loads(text)
    # 38 s of voiceover, a short tail and a three second end card.
    assert body["length_seconds"] == 41.4
    assert body["end_card_from_seconds"] == 38.4
    stills = [c for c in services.renderer.calls if "still" in c]
    assert stills[0]["frame"] == round(40.5 * 30)
    assert stills[1]["frame"] <= round(41.4 * 30) - 1
