/** Types of the props every template receives, and pure helpers over them. */

export type Word = { text: string; start: number; end: number };
export type Caption = { text: string; start: number; end: number; words: Word[] };
export type MouthShape = "closed" | "open" | "wide" | "round" | "teeth";
export type MouthCue = { time: number; shape: MouthShape };
export type OnScreenText = { text: string; start: number; end: number };
export type CtaStyle = "none" | "caption" | "woven" | "end_card";

export type VideoProps = {
  /** Length of the voiceover in seconds. */
  durationSeconds: number;
  /** File name of the voiceover inside the video's public folder, if any. */
  audio?: string;
  words: Word[];
  captions: Caption[];
  mouth: MouthCue[];
  hook: string;
  script: string;
  onScreenText: OnScreenText[];
  /** File names of app screenshots inside the video's public folder. */
  screenshots: string[];
  brand: { name: string; colors: string[]; logo?: string };
  cta: { style: CtaStyle; text: string };
  /** Free-form values a template may define for per-video variation. */
  variant?: Record<string, unknown>;
};

export const FPS = 30;
export const WIDTH = 1080;
export const HEIGHT = 1920;
export const END_CARD_SECONDS = 3;
export const TAIL_SECONDS = 0.4;

/** Platform interface covers these areas: keep text and key visuals inside. */
export const SAFE_AREA = { top: 220, bottom: 420, left: 60, right: 140 };

/** How long a caption stays on screen after its last word. */
const CAPTION_LINGER = 0.25;

export function activeCaption(captions: Caption[], time: number): Caption | undefined {
  return captions.find((c) => time >= c.start && time <= c.end + CAPTION_LINGER);
}

export function activeWordIndex(caption: Caption, time: number): number {
  let index = 0;
  caption.words.forEach((word, i) => {
    if (time >= word.start) index = i;
  });
  return index;
}

export function mouthAt(cues: MouthCue[], time: number): MouthShape {
  let shape: MouthShape = "closed";
  for (const cue of cues) {
    if (cue.time > time) break;
    shape = cue.shape;
  }
  return shape;
}

export function endCardSeconds(props: Pick<VideoProps, "cta">): number {
  return props.cta?.style === "end_card" ? END_CARD_SECONDS : 0;
}

export function totalFrames(
  props: Pick<VideoProps, "durationSeconds" | "cta">,
  fps: number = FPS,
): number {
  const seconds = Math.max(props.durationSeconds || 0, 1) + TAIL_SECONDS + endCardSeconds(props);
  return Math.max(1, Math.ceil(seconds * fps));
}

/** Black or white, whichever reads better on the given hex color. */
export function contrastColor(hex: string): string {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return "#ffffff";
  const value = parseInt(match[1], 16);
  const r = (value >> 16) & 255;
  const g = (value >> 8) & 255;
  const b = value & 255;
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.6 ? "#111111" : "#ffffff";
}

export function brandColor(props: Pick<VideoProps, "brand">, index: number, fallback: string) {
  return props.brand?.colors?.[index] ?? fallback;
}
