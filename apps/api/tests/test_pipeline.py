import pytest

from tests.fakes import Call, Fail, Say
from tests.test_projects import PNG
from vmp import models as m
from vmp.clients.elevenlabs import ElevenLabsError
from vmp.video import workspace as ws
from vmp.video.pipeline import ProductionUnavailable, choose_hook, produce

pytestmark = pytest.mark.anyio

SCRIPT = {
    "idea": "Three texts that kill a conversation",
    "script": "Stop texting like this. Here are three messages that end a chat, "
    "and what to send instead.",
    "caption": "Which one are you guilty of?",
    "hashtags": ["#dating", "texting", "datingtips"],
    "on_screen_text": [{"text": "3 texts to avoid", "start": 0.0, "end": 0.3}],
}
SUBMIT = [Call("submit_script", SCRIPT)]
PASS = [Call("submit_review", {"passed": True, "problems": []})]


def fail_review(*problems: str):
    return [Call("submit_review", {"passed": False, "problems": list(problems)})]


@pytest.fixture
def video(db, fmt):
    db.add(
        m.Hook(
            project_id=fmt.project_id,
            profile_id=fmt.profile_id,
            format_id=fmt.id,
            text="Stop texting like this",
        )
    )
    video = m.Video(
        project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id, is_sample=True
    )
    db.add(video)
    db.commit()
    return video


def reload(db, video) -> m.Video:
    db.expire_all()
    return db.get(m.Video, video.id)


async def test_a_video_is_scripted_voiced_rendered_and_reviewed(db, video, services, settings):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)

    status = await produce(video.id, services)

    assert status == "reviewed"
    v = reload(db, video)
    assert v.status == "reviewed"
    assert v.script.startswith("Stop texting like this.")
    assert v.caption == "Which one are you guilty of?"
    assert v.hashtags == ["dating", "texting", "datingtips"]
    assert v.template_version == 1
    assert v.attempts == 1
    assert v.review["passed"] is True
    assert v.duration_seconds and v.duration_seconds > 3
    assert services.storage.exists(v.storage_key)

    assert services.tts.calls[0]["voice_id"] == settings.elevenlabs_voice_id
    props = services.renderer.calls[0]["props"]
    assert props["hook"] == "Stop texting like this"
    assert props["audio"] == "audio.mp3"
    assert props["captions"][0]["words"][0]["text"] == "Stop"
    assert props["brand"]["name"] == "Amora"
    assert props["cta"]["style"] == "caption"
    assert (ws.video_dir(v) / "public" / "audio.mp3").read_bytes() == b"ID3fake-mp3"


async def test_on_screen_text_fractions_become_seconds(db, video, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    await produce(video.id, services)
    props = services.renderer.calls[0]["props"]
    duration = props["durationSeconds"]
    assert props["onScreenText"] == [
        {"text": "3 texts to avoid", "start": 0.0, "end": round(0.3 * duration, 3)}
    ]


async def test_the_hook_used_is_recorded(db, video, services):
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    await produce(video.id, services)
    hook = db.query(m.Hook).one()
    assert hook.use_count == 1
    assert hook.last_used_at is not None
    assert reload(db, video).hook_id == hook.id
    assert "Stop texting like this" in services.runner.requests_for("scriptwriter")[0].system_prompt


async def test_project_screenshots_are_copied_into_the_video_and_listed(
    db, video, services, project
):
    services.storage.save("projects/x/home.png", PNG, "image/png")
    db.add(
        m.ProjectAsset(
            project_id=project.id,
            kind="screenshot",
            filename="home.png",
            storage_key="projects/x/home.png",
            content_type="image/png",
            size=len(PNG),
        )
    )
    db.commit()
    services.runner.on(
        "scriptwriter", [Call("submit_script", {**SCRIPT, "screenshots": ["home.png"]})]
    )
    services.runner.on("reviewer", PASS)

    await produce(video.id, services)

    props = services.renderer.calls[0]["props"]
    assert props["screenshots"] == ["shot-1.png"]
    assert (ws.video_dir(reload(db, video)) / "public" / "shot-1.png").read_bytes() == PNG
    assert "home.png" in services.runner.requests_for("scriptwriter")[0].system_prompt


async def test_review_problems_go_to_the_video_agent_which_fixes_the_code(db, video, services):
    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on(
        "reviewer", fail_review("frame-03: the caption runs off the right edge"), PASS
    )
    services.runner.on("video_fix", [Call("decide", {"action": "fix", "note": "Wrapped captions"})])

    status = await produce(video.id, services)

    assert status == "reviewed"
    fix = services.runner.requests_for("video_fix")[0]
    assert "runs off the right edge" in fix.prompt
    assert len(services.runner.requests_for("scriptwriter")) == 1  # same script, rendered again
    assert len(services.renderer.calls) == 2
    assert len(services.tts.calls) == 1
    assert reload(db, video).attempts == 2


async def test_the_video_agent_can_choose_to_regenerate(db, video, services):
    services.runner.on("scriptwriter", SUBMIT, SUBMIT)
    services.runner.on("reviewer", fail_review("The script promises guaranteed dates"), PASS)
    services.runner.on("video_fix", [Call("decide", {"action": "regenerate"})])

    status = await produce(video.id, services)

    assert status == "reviewed"
    writers = services.runner.requests_for("scriptwriter")
    assert len(writers) == 2
    assert "guaranteed dates" in writers[1].prompt
    assert len(services.tts.calls) == 2


async def test_two_failed_reviews_fail_the_video_and_raise_a_notification(db, video, services):
    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("reviewer", fail_review("Text is cut off"))
    services.runner.on("video_fix", [Call("decide", {"action": "fix"})])

    status = await produce(video.id, services)

    assert status == "failed"
    v = reload(db, video)
    assert v.status == "failed"
    assert "Text is cut off" in v.error
    assert v.attempts == 2
    # The last render is kept, so the owner can watch what the review rejected.
    assert services.storage.read(v.storage_key)[4:8] == b"ftyp"
    notice = db.query(m.Notification).one()
    assert notice.kind == "video_failed"
    assert notice.severity == "error"


async def test_a_video_that_failed_review_cannot_be_published(db, video, services):
    from vmp.video import publish

    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("reviewer", fail_review("Text is cut off"))
    services.runner.on("video_fix", [Call("decide", {"action": "fix"})])
    assert await produce(video.id, services) == "failed"

    with pytest.raises(publish.PublishError, match="passed review"):
        publish.publish(db, reload(db, video), services)
    assert services.uploadpost.uploads == []


async def test_a_video_that_never_rendered_has_no_file(db, video, services):
    services.renderer.fail_times = 5
    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("video_fix", [Call("decide", {"action": "fix"})])

    assert await produce(video.id, services) == "failed"
    assert not reload(db, video).storage_key


async def test_a_fix_is_made_in_the_formats_template_and_saved_as_a_version(
    db, video, fmt, services
):
    def fix(request):
        (request.cwd / "index.tsx").write_text("// fixed", encoding="utf-8")
        return [Call("decide", {"action": "fix", "note": "Wrap long hooks"})]

    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("reviewer", fail_review("Hook text overflows"), PASS)
    services.runner.on("video_fix", fix)

    await produce(video.id, services)

    db.expire_all()
    fmt = db.get(m.Format, fmt.id)
    assert fmt.current_template_version == 2
    assert (ws.template_dir(fmt) / "index.tsx").read_text(encoding="utf-8") == "// fixed"
    v = reload(db, video)
    assert v.template_version == 2
    # The second render used the fixed code.
    assert (ws.video_dir(v) / "template" / "index.tsx").read_text(encoding="utf-8") == "// fixed"
    assert db.query(m.TemplateVersion).order_by(m.TemplateVersion.number).all()[-1].note == (
        "Wrap long hooks"
    )


async def test_review_findings_go_into_the_formats_own_video_agent_chat(db, video, fmt, services):
    from vmp.agents import chat

    session = chat.get_or_create_session(
        db, "video", project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id
    )
    session.sdk_session_id = "the-format-chat"
    db.commit()
    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("reviewer", fail_review("frame-03: the caption is cut off"), PASS)
    services.runner.on("video_fix", [Say("Wrapped it."), Call("decide", {"action": "fix"})])

    assert await produce(video.id, services) == "reviewed"

    fix = services.runner.requests_for("video_fix")[0]
    # The same agent that built the template, with its memory, in its own template folder.
    assert fix.resume == "the-format-chat"
    assert fix.cwd == ws.template_dir(fmt)
    assert "render_preview" in [t.name for t in fix.tools]
    v = reload(db, video)
    assert str(ws.video_dir(v) / "frames") in fix.prompt
    # The owner reads the exchange in the format's chat.
    db.expire_all()
    messages = chat.list_messages(db, session.id)
    assert [x.role for x in messages] == ["user", "assistant"]
    assert "the caption is cut off" in messages[0].content
    assert str(video.id) in messages[0].content
    assert messages[1].content == "Wrapped it."


async def test_a_fix_the_agent_already_saved_is_not_saved_twice(db, video, fmt, services):
    def fix(request):
        (request.cwd / "index.tsx").write_text("// fixed", encoding="utf-8")
        return [
            Call("save_template_version", {"note": "Mine"}),
            Call("decide", {"action": "fix", "note": "Again"}),
        ]

    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("reviewer", fail_review("Hook text overflows"), PASS)
    services.runner.on("video_fix", fix)

    await produce(video.id, services)

    assert [x.note for x in db.query(m.TemplateVersion).order_by(m.TemplateVersion.number)][1:] == [
        "Mine"
    ]
    assert reload(db, video).template_version == 2


async def test_a_wrongly_sized_render_fails_review_without_asking_the_reviewer(db, video, services):
    services.renderer.size = "1920x1080"
    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("video_fix", [Call("decide", {"action": "fix"})])

    status = await produce(video.id, services)

    assert status == "failed"
    assert services.runner.requests_for("reviewer") == []
    assert "1920x1080" in reload(db, video).error
    assert reload(db, video).review["kind"] == "technical"


async def test_a_video_without_audio_fails_review(db, video, services):
    services.renderer.audio = False
    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("video_fix", [Call("decide", {"action": "fix"})])
    assert await produce(video.id, services) == "failed"
    assert "no audio" in reload(db, video).error


async def test_a_render_error_goes_to_the_video_agent_once(db, video, services):
    services.renderer.fail_times = 1
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    services.runner.on("video_fix", [Call("decide", {"action": "fix", "note": "Fixed import"})])

    status = await produce(video.id, services)

    assert status == "reviewed"
    fix = services.runner.requests_for("video_fix")[0]
    assert "Module not found" in fix.prompt
    assert "failed to render" in fix.prompt


async def test_a_render_that_fails_twice_fails_the_video(db, video, services):
    services.renderer.fail_times = 5
    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("video_fix", [Call("decide", {"action": "fix"})])

    assert await produce(video.id, services) == "failed"
    assert "render failed twice" in reload(db, video).error
    assert len(services.runner.requests_for("video_fix")) == 1


async def test_an_agent_that_submits_no_script_fails_the_video(db, video, services):
    services.runner.on("scriptwriter", [Say("I would rather not.")])
    assert await produce(video.id, services) == "failed"
    assert "did not submit a script" in reload(db, video).error
    assert services.tts.calls == []


async def test_an_invalid_script_is_refused_by_the_tool(db, video, services):
    services.runner.on(
        "scriptwriter",
        [
            Call("submit_script", {"script": "Too short", "caption": "x"}),
            Call("submit_script", SCRIPT),
        ],
    )
    services.runner.on("reviewer", PASS)
    assert await produce(video.id, services) == "reviewed"
    first, second = services.runner.tool_results[0], services.runner.tool_results[1]
    assert first[1] is True and "too short" in first[2]
    assert second[1] is False


async def test_a_bad_elevenlabs_key_fails_the_video_with_the_reason(db, video, services):
    services.tts.error = ElevenLabsError(
        "ElevenLabs answered 401: invalid key", 401, "invalid_api_key"
    )
    services.runner.on("scriptwriter", SUBMIT)

    assert await produce(video.id, services) == "failed"
    assert "invalid key" in reload(db, video).error
    assert services.renderer.calls == []


async def test_a_rate_limited_voiceover_is_left_for_a_later_retry(db, video, services):
    services.tts.error = ElevenLabsError("ElevenLabs answered 429: slow down", 429)
    services.runner.on("scriptwriter", SUBMIT)
    with pytest.raises(ProductionUnavailable):
        await produce(video.id, services)
    assert reload(db, video).status != "failed"


async def test_claude_being_down_is_left_for_a_later_retry(db, video, services):
    services.runner.on("scriptwriter", [Fail("Claude API error: rate_limit", kind="rate_limit")])
    with pytest.raises(ProductionUnavailable):
        await produce(video.id, services)


async def test_a_reviewer_that_cannot_run_does_not_let_the_video_through(db, video, services):
    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("reviewer", [Fail("authentication_failed")])
    with pytest.raises(ProductionUnavailable):
        await produce(video.id, services)
    assert reload(db, video).status == "rendered"


async def test_every_third_video_gets_a_variation_and_samples_never_do(
    db, video, fmt, services, settings, monkeypatch
):
    monkeypatch.setattr(settings, "variation_every", 3)
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    services.runner.on("video_variation", [Say("Changed the hook entrance.")])

    await produce(video.id, services)  # a sample
    assert services.runner.requests_for("video_variation") == []

    videos = []
    for _ in range(3):
        v = m.Video(project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id)
        db.add(v)
        db.commit()
        videos.append(v)
        await produce(v.id, services)

    variations = services.runner.requests_for("video_variation")
    assert len(variations) == 1
    assert variations[0].cwd == ws.video_dir(videos[2]) / "template"
    assert variations[0].allowed_roots == [ws.video_dir(videos[2])]


async def test_a_variation_that_breaks_the_render_is_thrown_away(
    db, fmt, services, settings, monkeypatch
):
    monkeypatch.setattr(settings, "variation_every", 1)
    v = m.Video(project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id)
    db.add(v)
    db.commit()

    def vary(request):
        (request.cwd / "index.tsx").write_text("// broken variation", encoding="utf-8")
        return [Say("Tried something.")]

    services.renderer.fail_times = 1
    services.runner.on("scriptwriter", SUBMIT).on("reviewer", PASS)
    services.runner.on("video_variation", vary)

    assert await produce(v.id, services) == "reviewed"
    assert services.runner.requests_for("video_fix") == []
    restored = (ws.video_dir(v) / "template" / "index.tsx").read_text(encoding="utf-8")
    assert "registerVideo" in restored


async def test_the_fixing_agent_reads_the_videos_folder_and_writes_only_its_own(
    db, video, fmt, services
):
    from vmp.agents.runner import check_tool_path

    services.runner.on("scriptwriter", SUBMIT)
    services.runner.on("reviewer", fail_review("Text is cut off"), PASS)
    services.runner.on("video_fix", [Call("decide", {"action": "fix"})])
    await produce(video.id, services)
    fix = services.runner.requests_for("video_fix")[0]
    folder = ws.video_dir(reload(db, video))
    assert fix.allowed_roots == [ws.template_dir(fmt), ws.format_dir(fmt) / "preview"]
    assert folder in fix.read_only_roots

    def denied(tool, path):
        return check_tool_path(
            tool, {"file_path": str(path)}, fix.allowed_roots, fix.cwd, fix.read_only_roots
        )

    assert denied("Read", folder / "frames" / "frame-01.jpg") is None
    assert denied("Write", folder / "template" / "x.tsx")
    reviewer = services.runner.requests_for("reviewer")[0]
    assert reviewer.builtin_tools == ["Read"]
    assert "frame-01" in reviewer.system_prompt


def test_hooks_rotate_least_recently_used_first(db, fmt):
    old = m.Hook(
        project_id=fmt.project_id,
        profile_id=fmt.profile_id,
        format_id=fmt.id,
        text="used long ago",
        last_used_at=m.now().replace(year=2020),
        use_count=3,
    )
    fresh = m.Hook(
        project_id=fmt.project_id, profile_id=fmt.profile_id, format_id=fmt.id, text="never used"
    )
    retired = m.Hook(
        project_id=fmt.project_id,
        profile_id=fmt.profile_id,
        format_id=fmt.id,
        text="retired",
        status="retired",
    )
    db.add_all([old, fresh, retired])
    db.commit()

    assert choose_hook(db, fmt).text == "never used"
    fresh.last_used_at = m.now()
    db.commit()
    assert choose_hook(db, fmt).text == "used long ago"


def test_a_format_without_hooks_has_no_hook(db, fmt):
    assert choose_hook(db, fmt) is None
