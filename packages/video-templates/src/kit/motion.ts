/** Pure timing helpers for motion and sound. All times are seconds of the video. */

import type { Word } from "./timing";

const clamp01 = (x: number): number => Math.min(1, Math.max(0, x));

/** 0 → 1 from `at`, over `duration` seconds: fast first, settling, never past 1. */
export function enter(time: number, at: number, duration = 0.5): number {
  const x = clamp01((time - at) / duration);
  return 1 - Math.pow(1 - x, 4);
}

/** 1 → 0 from `at`. Exits are shorter than entrances and end at exactly 0. */
export function leave(time: number, at: number, duration = 0.26): number {
  const x = clamp01((time - at) / duration);
  return 1 - x * x * (3 - 2 * x);
}

/** How visible something is that enters at `from` and has left by `to`. */
export function presence(
  time: number,
  from: number,
  to: number,
  enterSeconds = 0.5,
  leaveSeconds = 0.26,
): number {
  return enter(time, from, enterSeconds) * leave(time, to - leaveSeconds, leaveSeconds);
}

/** The moment item number `index` of a group enters, when the group starts at `at`. */
export function stagger(index: number, at: number, gap = 0.12): number {
  return at + index * gap;
}

/** A number that counts from `from` to `to` between two moments. */
export function countTo(
  time: number,
  from: number,
  to: number,
  start: number,
  end: number,
): number {
  const progress = enter(time, start, Math.max(end - start, 0.001));
  return Math.round(from + (to - from) * progress);
}

/** The part of `text` typed so far, at `charsPerSecond`, starting at `start`. */
export function typed(text: string, time: number, start: number, charsPerSecond = 28): string {
  // The small extra keeps 0.2 s at 10 characters a second at 2 characters, not 1.9999.
  const count = Math.floor(Math.max(0, time - start) * charsPerSecond + 1e-6);
  return text.slice(0, count);
}

/** Which scene a moment falls in, given the second each scene starts at. */
export function sceneIndex(starts: number[], time: number): number {
  let index = 0;
  starts.forEach((start, i) => {
    if (time >= start) index = i;
  });
  return index;
}

const plain = (text: string): string => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");

/**
 * The second the voiceover says `phrase` (matched by its first word, ignoring case and
 * punctuation). Use it to land a visual on the exact word it illustrates.
 */
export function wordTime(words: Word[], phrase: string, after = 0): number | undefined {
  const wanted = phrase.split(/\s+/).map(plain).filter(Boolean);
  if (wanted.length === 0) return undefined;
  for (let i = 0; i + wanted.length <= words.length; i += 1) {
    if (words[i].start < after) continue;
    if (wanted.every((part, offset) => plain(words[i + offset].text) === part)) {
      return words[i].start;
    }
  }
  return undefined;
}

export type MusicMix = {
  /** Level of the music when nobody speaks, 0 to 1. */
  volume?: number;
  /** How much of that level is left under the voice, 0 to 1. */
  duck?: number;
  fadeIn?: number;
  fadeOut?: number;
};

/** A pause shorter than this is still "speaking": the music does not pump between words. */
const SPEECH_GAP = 0.45;
const DUCK_RAMP = 0.35;

function secondsFromSpeech(words: Word[], time: number): number {
  let nearest = Number.POSITIVE_INFINITY;
  for (let i = 0; i < words.length; i += 1) {
    const word = words[i];
    const next = words[i + 1];
    // Words that follow each other closely count as one stretch of speech.
    const end = next && next.start - word.end <= SPEECH_GAP ? next.start : word.end;
    if (time >= word.start && time <= end) return 0;
    nearest = Math.min(nearest, Math.abs(time - word.start), Math.abs(time - end));
  }
  return nearest;
}

/** The music's volume at a moment: under the voice, up in the pauses, faded at both ends. */
export function musicVolume(
  words: Word[],
  time: number,
  totalSeconds: number,
  mix: MusicMix = {},
): number {
  const { volume = 0.16, duck = 0.5, fadeIn = 0.4, fadeOut = 1.2 } = mix;
  const away = clamp01(secondsFromSpeech(words, time) / DUCK_RAMP);
  const level = volume * (duck + (1 - duck) * away);
  const start = clamp01(time / fadeIn);
  const end = clamp01((totalSeconds - time) / fadeOut);
  return level * start * end;
}
