import pytest

from vmp.video.speech import (
    Word,
    caption_groups,
    mouth_cues,
    words_from_characters,
)


def timings(text: str, step: float = 0.1):
    """Each character lasts `step` seconds, one after the other."""
    chars = list(text)
    starts = [round(i * step, 3) for i in range(len(chars))]
    ends = [round((i + 1) * step, 3) for i in range(len(chars))]
    return chars, starts, ends


def test_words_are_split_on_spaces_with_their_start_and_end():
    words = words_from_characters(*timings("Hi you"))
    assert words == [Word("Hi", 0.0, 0.2), Word("you", 0.3, 0.6)]


def test_punctuation_stays_attached_to_its_word():
    words = words_from_characters(*timings("Stop. Really?"))
    assert [w.text for w in words] == ["Stop.", "Really?"]


def test_repeated_spaces_and_line_breaks_do_not_make_empty_words():
    words = words_from_characters(*timings("a  b\n\nc "))
    assert [w.text for w in words] == ["a", "b", "c"]


def test_no_characters_gives_no_words():
    assert words_from_characters([], [], []) == []


def test_mismatched_timing_lists_are_refused():
    with pytest.raises(ValueError):
        words_from_characters(["a", "b"], [0.0], [0.1, 0.2])


def test_captions_group_a_few_words_and_cover_their_time_span():
    words = words_from_characters(*timings("one two three four five"))
    groups = caption_groups(words, max_words=2, max_chars=40)
    assert [g.text for g in groups] == ["one two", "three four", "five"]
    assert groups[0].start == words[0].start
    assert groups[0].end == words[1].end
    assert [w.text for w in groups[1].words] == ["three", "four"]


def test_captions_break_when_the_line_would_get_too_long():
    words = words_from_characters(*timings("extraordinary circumstances ok"))
    groups = caption_groups(words, max_words=5, max_chars=16)
    assert [g.text for g in groups] == ["extraordinary", "circumstances ok"]


def test_captions_break_at_the_end_of_a_sentence():
    words = words_from_characters(*timings("Stop. Do this now"))
    groups = caption_groups(words, max_words=4, max_chars=40)
    assert [g.text for g in groups] == ["Stop.", "Do this now"]


def test_captions_break_at_a_long_pause():
    words = [Word("wait", 0.0, 0.3), Word("for", 0.35, 0.5), Word("it", 2.0, 2.2)]
    groups = caption_groups(words, max_words=5, max_chars=40, max_gap=0.6)
    assert [g.text for g in groups] == ["wait for", "it"]


def test_mouth_cues_start_closed_follow_the_sounds_and_end_closed():
    chars, starts, ends = timings("mama o")
    cues = mouth_cues(chars, starts, ends)
    shapes = [c.shape for c in cues]
    assert shapes[0] == "closed"  # m
    assert "open" in shapes  # a
    assert "round" in shapes  # o
    assert shapes[-1] == "closed"
    assert cues[-1].time == ends[-1]
    assert [c.time for c in cues] == sorted(c.time for c in cues)


def test_mouth_cues_merge_repeated_shapes():
    chars, starts, ends = timings("aaaa")
    cues = mouth_cues(chars, starts, ends)
    assert [c.shape for c in cues] == ["open", "closed"]


def test_mouth_closes_during_a_pause():
    chars = ["a", " ", "a"]
    cues = mouth_cues(chars, [0.0, 0.1, 1.0], [0.1, 1.0, 1.1])
    assert [c.shape for c in cues] == ["open", "closed", "open", "closed"]
    assert cues[1].time == 0.1


def test_mouth_cues_for_silence_are_empty():
    assert mouth_cues([], [], []) == []
