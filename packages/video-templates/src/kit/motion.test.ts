import { describe, expect, it } from "vitest";
import {
  countTo,
  enter,
  leave,
  musicVolume,
  presence,
  sceneIndex,
  stagger,
  typed,
  wordTime,
} from "./motion";

const words = [
  { text: "Stop", start: 0.0, end: 0.3 },
  { text: "texting", start: 0.35, end: 0.8 },
  { text: "her", start: 0.85, end: 1.0 },
  { text: "first.", start: 1.05, end: 1.5 },
  { text: "Plus", start: 3.0, end: 3.3 },
  { text: "nine!", start: 3.35, end: 3.8 },
];

describe("enter", () => {
  it("is 0 before its moment and 1 once it has settled", () => {
    expect(enter(0.9, 1, 0.5)).toBe(0);
    expect(enter(1.5, 1, 0.5)).toBe(1);
    expect(enter(9, 1, 0.5)).toBe(1);
  });

  it("moves fast first and never overshoots", () => {
    const half = enter(1.25, 1, 0.5);
    expect(half).toBeGreaterThan(0.5);
    expect(half).toBeLessThan(1);
    for (let t = 1; t <= 1.5; t += 0.01) {
      expect(enter(t, 1, 0.5)).toBeLessThanOrEqual(1);
    }
  });
});

describe("leave", () => {
  it("is 1 until its moment and exactly 0 after it", () => {
    expect(leave(1.9, 2, 0.26)).toBe(1);
    expect(leave(2.26, 2, 0.26)).toBe(0);
    expect(leave(5, 2, 0.26)).toBe(0);
  });
});

describe("presence", () => {
  it("is visible only between its two moments", () => {
    expect(presence(0.5, 1, 3)).toBe(0);
    expect(presence(2, 1, 3)).toBe(1);
    expect(presence(4, 1, 3)).toBe(0);
  });
});

describe("stagger", () => {
  it("gives each item a later moment", () => {
    expect(stagger(0, 2, 0.12)).toBe(2);
    expect(stagger(3, 2, 0.12)).toBeCloseTo(2.36);
  });
});

describe("countTo", () => {
  it("counts from one number to the other over its span", () => {
    expect(countTo(0, 41, 50, 1, 2)).toBe(41);
    expect(countTo(2, 41, 50, 1, 2)).toBe(50);
    const mid = countTo(1.5, 41, 50, 1, 2);
    expect(mid).toBeGreaterThan(41);
    expect(mid).toBeLessThan(50);
  });

  it("counts down as well", () => {
    expect(countTo(3, 50, 44, 1, 2)).toBe(44);
  });
});

describe("typed", () => {
  it("shows as many characters as were typed so far", () => {
    expect(typed("Hello", 0, 1, 10)).toBe("");
    expect(typed("Hello", 1.2, 1, 10)).toBe("He");
    expect(typed("Hello", 9, 1, 10)).toBe("Hello");
  });
});

describe("sceneIndex", () => {
  it("finds the scene a moment falls in, and stays on the last one", () => {
    const starts = [0, 2.5, 6];
    expect(sceneIndex(starts, 0)).toBe(0);
    expect(sceneIndex(starts, 2.5)).toBe(1);
    expect(sceneIndex(starts, 5.9)).toBe(1);
    expect(sceneIndex(starts, 60)).toBe(2);
  });
});

describe("wordTime", () => {
  it("gives the second a word is spoken at, whatever its case or punctuation", () => {
    expect(wordTime(words, "first")).toBe(1.05);
    expect(wordTime(words, "NINE")).toBe(3.35);
  });

  it("finds a phrase by its first word", () => {
    expect(wordTime(words, "plus nine")).toBe(3.0);
    expect(wordTime(words, "texting her")).toBe(0.35);
  });

  it("is undefined when the words are not in the voiceover", () => {
    expect(wordTime(words, "minus six")).toBeUndefined();
    expect(wordTime(words, "")).toBeUndefined();
  });

  it("can start looking after a given second", () => {
    const twice = [...words, { text: "first", start: 5, end: 5.3 }];
    expect(wordTime(twice, "first", 2)).toBe(5);
  });
});

describe("musicVolume", () => {
  const total = 8;

  it("is lower while the voice speaks than in a pause", () => {
    const speaking = musicVolume(words, 0.6, total);
    const pause = musicVolume(words, 2.3, total);
    expect(speaking).toBeLessThan(pause);
    expect(speaking).toBeGreaterThan(0);
  });

  it("does not jump between the words of one sentence", () => {
    expect(musicVolume(words, 0.82, total)).toBeCloseTo(musicVolume(words, 0.6, total), 3);
  });

  it("fades in at the start and out at the end", () => {
    expect(musicVolume([], 0, total)).toBe(0);
    expect(musicVolume([], total, total)).toBe(0);
    expect(musicVolume([], 4, total)).toBeGreaterThan(musicVolume([], total - 0.3, total));
  });

  it("never plays louder than the level it was given", () => {
    for (let t = 0; t <= total; t += 0.05) {
      expect(musicVolume(words, t, total, { volume: 0.2 })).toBeLessThanOrEqual(0.2);
    }
  });
});
