import pytest

from tests.fakes import make_test_video
from vmp.video.media import MediaError, MediaInfo, extract_frames, probe, technical_problems


def test_probe_reads_size_duration_and_audio(tmp_path):
    path = make_test_video(tmp_path / "ok.mp4", seconds=4)
    info = probe(path)
    assert (info.width, info.height) == (1080, 1920)
    assert info.has_audio and info.has_video
    assert 3.8 < info.duration < 4.3


def test_probe_of_a_missing_file_is_an_error(tmp_path):
    with pytest.raises(MediaError):
        probe(tmp_path / "nope.mp4")


def test_probe_of_a_file_that_is_not_media_is_an_error(tmp_path):
    bad = tmp_path / "bad.mp4"
    bad.write_text("not a video")
    with pytest.raises(MediaError):
        probe(bad)


def test_a_good_video_has_no_technical_problems():
    info = MediaInfo(1080, 1920, 21.0, True, True)
    assert technical_problems(info, voiceover_seconds=20.5) == []


def test_wrong_size_is_a_problem():
    problems = technical_problems(MediaInfo(1920, 1080, 20.0, True, True))
    assert any("1920x1080" in p for p in problems)


def test_missing_audio_is_a_problem(tmp_path):
    path = make_test_video(tmp_path / "silent.mp4", seconds=4, audio=False)
    problems = technical_problems(probe(path))
    assert any("no audio" in p for p in problems)


def test_a_video_much_shorter_than_its_voiceover_is_a_problem():
    problems = technical_problems(MediaInfo(1080, 1920, 8.0, True, True), voiceover_seconds=20.0)
    assert any("voiceover" in p for p in problems)


def test_a_very_short_video_is_a_problem():
    problems = technical_problems(MediaInfo(1080, 1920, 1.0, True, True))
    assert any("only" in p for p in problems)


def test_an_end_card_after_the_voiceover_is_not_a_problem():
    info = MediaInfo(1080, 1920, 23.4, True, True)
    assert technical_problems(info, voiceover_seconds=20.0) == []


def test_extract_frames_spreads_them_over_the_video(tmp_path):
    path = make_test_video(tmp_path / "ok.mp4", seconds=4)
    frames = extract_frames(path, tmp_path / "frames", count=4)
    assert len(frames) == 4
    assert all(f.is_file() and f.stat().st_size > 0 for f in frames)
    assert frames[0].name == "frame-01-at-0.5s.jpg"
    assert frames[-1].name.startswith("frame-04-at-3.")


def test_extract_frames_replaces_frames_of_an_earlier_attempt(tmp_path):
    path = make_test_video(tmp_path / "ok.mp4", seconds=4)
    out = tmp_path / "frames"
    extract_frames(path, out, count=5)
    frames = extract_frames(path, out, count=2)
    assert len(list(out.glob("frame-*.jpg"))) == 2
    assert len(frames) == 2
