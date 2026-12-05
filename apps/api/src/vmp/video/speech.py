"""Turns character timings from the voiceover into words, captions and mouth shapes."""

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Word:
    text: str
    start: float
    end: float


@dataclass
class Caption:
    text: str
    start: float
    end: float
    words: list[Word] = field(default_factory=list)


@dataclass
class MouthCue:
    time: float
    shape: str  # closed, open, wide, round, teeth


SENTENCE_END = (".", "!", "?")

# A deliberately small set of mouth shapes: enough to read as speech at video speed.
_SHAPES = {
    **dict.fromkeys("mbp", "closed"),
    **dict.fromkeys("aáàâä", "open"),
    **dict.fromkeys("eiéèêíy", "wide"),
    **dict.fromkeys("ouwóöúüq", "round"),
    **dict.fromkeys("fvszcjxtdnlrkgh", "teeth"),
}


def words_from_characters(
    characters: list[str], starts: list[float], ends: list[float]
) -> list[Word]:
    if not (len(characters) == len(starts) == len(ends)):
        raise ValueError("characters, starts and ends must have the same length")
    words: list[Word] = []
    text, start, end = "", 0.0, 0.0
    for char, char_start, char_end in zip(characters, starts, ends, strict=True):
        if char.isspace():
            if text:
                words.append(Word(text, start, end))
                text = ""
            continue
        if not text:
            start = char_start
        text += char
        end = char_end
    if text:
        words.append(Word(text, start, end))
    return words


def caption_groups(
    words: list[Word], *, max_words: int = 3, max_chars: int = 18, max_gap: float = 0.6
) -> list[Caption]:
    """Group words into short on-screen captions.

    A caption ends when it is full, at the end of a sentence, or before a long pause.
    """
    groups: list[Caption] = []
    current: list[Word] = []

    def flush() -> None:
        if current:
            groups.append(
                Caption(
                    " ".join(w.text for w in current), current[0].start, current[-1].end, [*current]
                )
            )
            current.clear()

    for word in words:
        if current:
            length = len(" ".join(w.text for w in current)) + 1 + len(word.text)
            too_long = length > max_chars
            paused = word.start - current[-1].end > max_gap
            if len(current) >= max_words or too_long or paused:
                flush()
        current.append(word)
        if word.text.endswith(SENTENCE_END):
            flush()
    flush()
    return groups


def mouth_cues(
    characters: list[str], starts: list[float], ends: list[float], *, pause: float = 0.15
) -> list[MouthCue]:
    """Mouth shape changes over time. The mouth closes during pauses and at the end."""
    cues: list[MouthCue] = []

    def add(time: float, shape: str) -> None:
        if not cues or cues[-1].shape != shape:
            cues.append(MouthCue(round(time, 3), shape))

    last_end: float | None = None
    for char, start, end in zip(characters, starts, ends, strict=True):
        shape = _SHAPES.get(char.lower())
        if shape is None:
            continue  # spaces and punctuation do not move the mouth
        if last_end is not None and start - last_end > pause:
            add(last_end, "closed")
        add(start, shape)
        last_end = end
    if last_end is not None:
        add(last_end, "closed")
    return cues


def speech_props(characters: list[str], starts: list[float], ends: list[float]) -> dict[str, Any]:
    """Everything a template needs to follow the voiceover."""
    words = words_from_characters(characters, starts, ends)
    return {
        "durationSeconds": round(ends[-1], 3) if ends else 0.0,
        "words": [asdict(w) for w in words],
        "captions": [asdict(c) for c in caption_groups(words)],
        "mouth": [asdict(c) for c in mouth_cues(characters, starts, ends)],
    }
