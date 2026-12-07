import shutil
import subprocess
from pathlib import Path

import pytest

from vmp.settings import get_settings
from vmp.video.media import probe
from vmp.video.render import NodeRenderer, RenderError

PROPS = {
    "durationSeconds": 3,
    "audio": "audio.mp3",
    "hook": "Stop texting like this",
    "script": "Stop texting like this.",
    "words": [],
    "captions": [
        {
            "text": "Stop texting",
            "start": 0.2,
            "end": 1.2,
            "words": [
                {"text": "Stop", "start": 0.2, "end": 0.6},
                {"text": "texting", "start": 0.7, "end": 1.2},
            ],
        }
    ],
    "mouth": [{"time": 0.2, "shape": "open"}, {"time": 1.2, "shape": "closed"}],
    "onScreenText": [],
    "screenshots": [],
    "brand": {"name": "Amora", "colors": ["#ff3366", "#1a0b2e", "#ffe14d"]},
    "cta": {"style": "caption", "text": ""},
}


def test_a_missing_render_script_is_reported(tmp_path):
    renderer = NodeRenderer(tmp_path / "nowhere")
    with pytest.raises(RenderError) as excinfo:
        renderer.render(tmp_path, PROPS, tmp_path, tmp_path / "out.mp4")
    assert "render script not found" in str(excinfo.value)


def test_a_failing_render_raises_with_the_scripts_error(tmp_path):
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "render.mjs").write_text(
        "process.stdout.write(JSON.stringify("
        '{ok:false,error:"Module not found: ./Missing"})+"\\n");'
        "process.exit(1);",
        encoding="utf-8",
    )
    with pytest.raises(RenderError) as excinfo:
        NodeRenderer(package).render(tmp_path, PROPS, tmp_path, tmp_path / "out" / "v.mp4")
    assert "Module not found" in str(excinfo.value)
    # The props were written where the script was told to read them.
    assert (tmp_path / "out" / "v.props.json").is_file()


def test_a_render_that_was_stopped_without_a_word_says_so(tmp_path):
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "render.mjs").write_text("process.exit(137);", encoding="utf-8")
    with pytest.raises(RenderError) as excinfo:
        NodeRenderer(package).render(tmp_path, PROPS, tmp_path, tmp_path / "out" / "v.mp4")
    message = str(excinfo.value)
    assert "137" in message
    assert "memory" in message and "again" in message
    assert "unknown error" not in message


def test_success_without_a_file_is_an_error(tmp_path):
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "render.mjs").write_text(
        'process.stdout.write(JSON.stringify({ok:true,width:1080,height:1920})+"\\n");',
        encoding="utf-8",
    )
    with pytest.raises(RenderError) as excinfo:
        NodeRenderer(package).render(tmp_path, PROPS, tmp_path, tmp_path / "v.mp4")
    assert "no file" in str(excinfo.value)


@pytest.mark.slow
def test_the_starter_template_renders_a_vertical_video_with_audio(tmp_path: Path):
    """A real Remotion render of a template that lives outside the package."""
    package = get_settings().video_templates_dir
    template = tmp_path / "template"
    shutil.copytree(package / "starter", template)
    public = tmp_path / "public"
    public.mkdir()
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=330:duration=3",
            "-q:a",
            "5",
            str(public / "audio.mp3"),
        ],
        check=True,
    )

    info = NodeRenderer(package).render(template, PROPS, public, tmp_path / "out.mp4")

    media = probe(info.path)
    assert (media.width, media.height) == (1080, 1920)
    assert media.has_audio
    assert 3.0 <= media.duration <= 4.0


@pytest.mark.slow
def test_a_still_frame_can_be_rendered(tmp_path: Path):
    package = get_settings().video_templates_dir
    template = tmp_path / "template"
    shutil.copytree(package / "starter", template)
    public = tmp_path / "public"
    public.mkdir()
    props = {**PROPS, "audio": None}
    info = NodeRenderer(package).still(template, props, public, tmp_path / "frame.png", frame=30)
    assert info.path.stat().st_size > 1000
