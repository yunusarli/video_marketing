import { describe, expect, it } from "vitest";
import {
  activeCaption,
  activeWordIndex,
  contrastColor,
  mouthAt,
  totalFrames,
  type VideoProps,
} from "./timing";

const captions = [
  {
    text: "Stop doing",
    start: 0,
    end: 0.8,
    words: [
      { text: "Stop", start: 0, end: 0.3 },
      { text: "doing", start: 0.4, end: 0.8 },
    ],
  },
  { text: "this", start: 1.5, end: 1.9, words: [{ text: "this", start: 1.5, end: 1.9 }] },
];

describe("activeCaption", () => {
  it("returns the caption being spoken", () => {
    expect(activeCaption(captions, 0.5)?.text).toBe("Stop doing");
    expect(activeCaption(captions, 1.6)?.text).toBe("this");
  });

  it("keeps a caption on screen briefly after it ends", () => {
    expect(activeCaption(captions, 0.95)?.text).toBe("Stop doing");
  });

  it("returns nothing during a long pause and after the end", () => {
    expect(activeCaption(captions, 1.3)).toBeUndefined();
    expect(activeCaption(captions, 5)).toBeUndefined();
  });
});

describe("activeWordIndex", () => {
  it("is the last word that has started", () => {
    expect(activeWordIndex(captions[0], 0.1)).toBe(0);
    expect(activeWordIndex(captions[0], 0.35)).toBe(0);
    expect(activeWordIndex(captions[0], 0.5)).toBe(1);
  });
});

describe("mouthAt", () => {
  const cues = [
    { time: 0, shape: "closed" as const },
    { time: 0.2, shape: "open" as const },
    { time: 0.5, shape: "round" as const },
    { time: 0.9, shape: "closed" as const },
  ];

  it("is the most recent cue", () => {
    expect(mouthAt(cues, 0.1)).toBe("closed");
    expect(mouthAt(cues, 0.25)).toBe("open");
    expect(mouthAt(cues, 0.6)).toBe("round");
    expect(mouthAt(cues, 3)).toBe("closed");
  });

  it("is closed when there are no cues", () => {
    expect(mouthAt([], 1)).toBe("closed");
  });
});

describe("totalFrames", () => {
  const base = { durationSeconds: 10, cta: { style: "caption", text: "" } } as VideoProps;

  it("covers the voiceover plus a short tail", () => {
    expect(totalFrames(base, 30)).toBe(312);
  });

  it("adds time for an end card", () => {
    expect(totalFrames({ ...base, cta: { style: "end_card", text: "Get it" } }, 30)).toBe(402);
  });

  it("never returns zero frames", () => {
    expect(totalFrames({ ...base, durationSeconds: 0 }, 30)).toBeGreaterThan(0);
  });
});

describe("contrastColor", () => {
  it("picks dark text on light colors and light text on dark colors", () => {
    expect(contrastColor("#ffffff")).toBe("#111111");
    expect(contrastColor("#101820")).toBe("#ffffff");
    expect(contrastColor("not-a-color")).toBe("#ffffff");
  });
});
