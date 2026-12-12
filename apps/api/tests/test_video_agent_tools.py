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


# --- music and sound effects -------------------------------------------------------------


def audio_dir(fmt):
    return ws.template_dir(fmt) / "audio"


async def test_the_video_agent_can_have_a_music_bed_made_for_its_format(db, fmt, services):
    is_error, text = await call(
        db,
        fmt,
        "make_music",
        {"name": "bed", "description": "Warm lo-fi bed, 84 bpm, no vocals", "seconds": 40},
    )

    assert not is_error, text
    assert (audio_dir(fmt) / "bed.mp3").read_bytes() == b"ID3fake-music"
    assert services.tts.music == [
        {"description": "Warm lo-fi bed, 84 bpm, no vocals", "seconds": 40.0}
    ]
    # The answer says how to use it, so the agent does not have to guess.
    assert 'import bed_audio from "./audio/bed.mp3"' in text
    assert "<Music src={bed_audio}" in text


async def test_the_video_agent_can_have_a_sound_effect_made(db, fmt, services):
    is_error, text = await call(
        db, fmt, "make_sound", {"name": "hit", "description": "soft low thud, dry", "seconds": 0.6}
    )

    assert not is_error, text
    assert (audio_dir(fmt) / "hit.mp3").read_bytes() == b"ID3fake-sound"
    assert services.tts.sounds == [{"description": "soft low thud, dry", "seconds": 0.6}]
    assert 'import hit_audio from "./audio/hit.mp3"' in text
    assert "<Sfx src={hit_audio}" in text


async def test_audio_is_part_of_the_template_and_saved_with_its_versions(db, fmt, services):
    await call(db, fmt, "make_sound", {"name": "ding", "description": "short bright ding"})
    is_error, text = await call(db, fmt, "save_template_version", {"note": "with a ding"})
    assert not is_error, text

    db.refresh(fmt)
    assert (ws.version_dir(fmt, fmt.current_template_version) / "audio" / "ding.mp3").is_file()


@pytest.mark.parametrize("name", ["", "My Bed", "../escape", "a/b", "bed.mp3", "x" * 50])
async def test_an_audio_name_must_be_a_plain_short_word(db, fmt, services, name):
    is_error, text = await call(
        db, fmt, "make_music", {"name": name, "description": "calm bed", "seconds": 30}
    )
    assert is_error and "name" in text
    assert services.tts.music == []


async def test_music_length_is_kept_within_bounds(db, fmt, services):
    is_error, text = await call(
        db, fmt, "make_music", {"name": "bed", "description": "calm bed", "seconds": 600}
    )
    assert is_error and "seconds" in text
    assert services.tts.music == []


async def test_a_description_that_names_no_sound_is_refused(db, fmt, services):
    is_error, text = await call(db, fmt, "make_music", {"name": "bed", "description": " "})
    assert is_error and "description" in text
    assert services.tts.music == []


@pytest.mark.parametrize(
    ("tool", "seconds"),
    [("make_music", 5), ("make_music", 61), ("make_sound", 0.4), ("make_sound", 11)],
)
async def test_a_length_out_of_bounds_is_refused_before_anything_is_made(
    db, fmt, services, tool, seconds
):
    is_error, text = await call(
        db, fmt, tool, {"name": "thing", "description": "a calm steady sound", "seconds": seconds}
    )
    assert is_error and "seconds" in text
    assert services.tts.music == [] and services.tts.sounds == []


async def test_a_sound_name_must_be_a_plain_short_word_too(db, fmt, services):
    is_error, text = await call(
        db, fmt, "make_sound", {"name": "../hit", "description": "soft low thud"}
    )
    assert is_error and "name" in text
    assert services.tts.sounds == []


async def test_a_name_that_is_a_word_of_the_language_still_gives_code_that_compiles(
    db, fmt, services
):
    is_error, text = await call(
        db, fmt, "make_sound", {"name": "default", "description": "soft low thud"}
    )
    assert not is_error, text
    assert 'import default_audio from "./audio/default.mp3"' in text


async def test_a_file_is_never_replaced_without_being_deleted_first(db, fmt, services):
    await call(db, fmt, "make_music", {"name": "bed", "description": "calm bed", "seconds": 30})

    is_error, text = await call(
        db, fmt, "make_sound", {"name": "bed", "description": "soft low thud"}
    )

    assert is_error and "already exists" in text
    assert services.tts.sounds == []
    assert (audio_dir(fmt) / "bed.mp3").read_bytes() == b"ID3fake-music"


async def test_without_an_elevenlabs_key_the_agent_is_told_to_tell_the_owner(db, fmt, services):
    from vmp.clients.elevenlabs import NotConfigured

    services.tts.error = NotConfigured()

    is_error, text = await call(
        db, fmt, "make_sound", {"name": "hit", "description": "soft low thud"}
    )

    assert is_error and "not configured" in text and "tell the owner" in text.lower()


async def test_a_format_cannot_have_sounds_made_without_end(db, fmt, services, settings):
    settings.max_sounds_per_format = 2
    for n in range(2):
        await call(db, fmt, "make_sound", {"name": f"hit{n}", "description": "soft low thud"})

    is_error, text = await call(
        db, fmt, "make_sound", {"name": "more", "description": "soft low thud"}
    )

    assert is_error and "allowance" in text
    assert len(services.tts.sounds) == 2


async def test_what_the_service_refuses_is_told_to_the_agent_in_plain_words(db, fmt, services):
    from vmp.clients.elevenlabs import ElevenLabsError

    services.tts.error = ElevenLabsError("ElevenLabs answered 402: Upgrade your plan", 402)

    is_error, text = await call(
        db, fmt, "make_music", {"name": "bed", "description": "calm bed", "seconds": 30}
    )

    assert is_error
    assert "Upgrade your plan" in text
    assert "tell the owner" in text.lower()
    assert not (audio_dir(fmt) / "bed.mp3").exists()


async def test_a_format_cannot_have_music_made_without_end(db, fmt, services, settings):
    for n in range(settings.max_music_per_format):
        is_error, text = await call(
            db, fmt, "make_music", {"name": f"bed{n}", "description": "calm bed", "seconds": 30}
        )
        assert not is_error, text

    is_error, text = await call(
        db, fmt, "make_music", {"name": "one-more", "description": "calm bed", "seconds": 30}
    )

    assert is_error and str(settings.max_music_per_format) in text
    assert len(services.tts.music) == settings.max_music_per_format


async def test_the_count_of_music_made_survives_restoring_an_older_version(db, fmt, services):
    await call(db, fmt, "save_template_version", {"note": "before any music"})
    db.refresh(fmt)
    first = fmt.current_template_version
    await call(db, fmt, "make_music", {"name": "bed", "description": "calm bed", "seconds": 30})
    await call(db, fmt, "save_template_version", {"note": "with music"})

    await call(db, fmt, "restore_template_version", {"number": first})
    is_error, text = await call(db, fmt, "list_audio")

    assert not is_error, text
    listed_audio = json.loads(text)
    assert listed_audio["files"] == []
    assert listed_audio["music_made"] == 1


async def test_the_agent_can_see_and_remove_its_audio(db, fmt, services):
    await call(db, fmt, "make_music", {"name": "bed", "description": "calm bed", "seconds": 30})
    await call(db, fmt, "make_sound", {"name": "hit", "description": "soft thud"})

    _, text = await call(db, fmt, "list_audio")
    files = {entry["file"]: entry for entry in json.loads(text)["files"]}
    assert set(files) == {"audio/bed.mp3", "audio/hit.mp3"}
    assert files["audio/bed.mp3"]["kind"] == "music"
    assert files["audio/bed.mp3"]["description"] == "calm bed"

    is_error, text = await call(db, fmt, "delete_audio", {"name": "bed"})
    assert not is_error, text
    assert not (audio_dir(fmt) / "bed.mp3").exists()

    is_error, text = await call(db, fmt, "delete_audio", {"name": "bed"})
    assert is_error


async def test_the_video_agent_is_told_about_its_sound_tools(db, fmt, services):
    request = build_request(db, "video", Scope(fmt.project_id, fmt.profile_id, fmt.id), "hi")
    assert {"make_music", "make_sound", "list_audio", "delete_audio"} <= {
        t.name for t in request.tools
    }
    assert "make_music" in request.system_prompt
