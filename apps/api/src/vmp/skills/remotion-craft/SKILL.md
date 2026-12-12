---
name: remotion-craft
description: How to write correct, deterministic Remotion code for a template in this platform, including timing, sequencing, text fitting and audio. Read before writing or changing template code.
---

# Remotion, as used here

Templates run on Remotion 4 with React 19. Only `remotion` and `@vmp/video-kit` can be
imported; nothing else is installed.

## Animation is a function of the frame

- Every value that changes comes from `useCurrentFrame()` (or the kit's `useTime()`, in
  seconds). CSS `transition`, CSS `animation`, `setTimeout`, `requestAnimationFrame` and
  `Date` do not render: each frame is drawn on its own, possibly out of order.
- No randomness per render. Use `random("some-seed")` from `remotion` when you need variety.
- The same props must always give the same video.

## Timing

```tsx
import { Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

const frame = useCurrentFrame();
const { fps } = useVideoConfig();

// Always clamp, or the value keeps going past the range.
const opacity = interpolate(frame, [0, 0.4 * fps], [0, 1], {
  extrapolateLeft: "clamp",
  extrapolateRight: "clamp",
  easing: Easing.bezier(0.16, 1, 0.3, 1),
});
```

- Think in seconds and multiply by `fps`; never hard-code frame counts.
- `Easing.bezier(0.16, 1, 0.3, 1)` is a fast-then-settle entrance. `Easing.spring({ damping: 200 })`
  gives a push with no bounce. `spring({ frame, fps, config: { damping: 200 } })` is the same
  idea as a value from 0 to 1.
- Several keyframes: `interpolate(frame, [0, 1 * fps, 4 * fps, 4.3 * fps], [0, 1, 1, 0], {...})`.
- The kit's helpers work in seconds and are already clamped and eased: `enter(time, at)`,
  `leave(time, at)`, `presence(time, from, to)`, `stagger(index, at)`,
  `countTo(time, from, to, start, end)`, `typed(text, time, start)`, `sceneIndex(starts, time)`.
  Prefer them: less code, fewer mistakes.

## Sequencing

```tsx
import { Sequence, Series } from "remotion";

// Inside a Sequence, useCurrentFrame() starts again at 0.
<Sequence from={Math.round(2 * fps)} durationInFrames={Math.round(3 * fps)} layout="none">
  <Scene />
</Sequence>
```

- `Sequence` shifts time for its children and unmounts them outside its span. Use
  `layout="none"` when the child positions itself.
- `from` and `durationInFrames` must be whole numbers: round them.
- `durationInFrames` must be at least 1. Guard short or missing beats with `Math.max(1, ...)`.
- The composition's length is set by the kit from the voiceover (`durationSeconds`, a short
  tail, and 3 seconds of end card when the call to action is `end_card`). Do not assume a
  length: read `useVideoConfig().durationInFrames`.

## Timing from the voice

The props carry the voiceover's timing. Build the video from it, never from fixed seconds.

- `props.words`: every spoken word with `start` and `end` in seconds.
- `props.captions`: the words grouped into short lines, each with its own span.
- `wordTime(props.words, "plus nine")` gives the second a word or phrase is spoken, or
  `undefined`. Always handle `undefined` with a fallback (a fraction of `durationSeconds`).
- Find beats in the script itself: sentence ends, markers the format's scripts always use
  ("A:", "B:", "Time's up"), numbers. When a marker is missing, fall back to even spacing;
  a template must never crash or leave a scene empty because one word was different.

## Text

- Never let text overflow. Give text boxes a width, `overflowWrap: "break-word"`, and pick
  the font size from the length: `fontSize: text.length > 60 ? 64 : 88`.
- Long values come from the script: a name, a message, a number with a unit. Test with the
  longest plausible one.
- Line height 1.05 to 1.2 for headlines. `fontVariantNumeric: "tabular-nums"` on anything
  that counts, so digits do not jitter.
- Use `transform` for movement and scale (`translateY`, `scale`), and `opacity` for fades.
  Animating `top`, `left`, `width` or `font-size` makes text reflow and shimmer.

## Layers

- `AbsoluteFill` is a full-frame layer. Later children draw on top.
- Keep content inside the kit's `SafeArea`. Backgrounds go outside it, full frame.
- An element that is not visible should return `null`, not render at opacity 0: it keeps
  frames cheap to draw.
- Keep `useCurrentFrame()` in the smallest component that needs it.

## Images

- App screenshots arrive by name in `props.screenshots`; the logo in `props.brand.logo`. Show
  them with `<Img src={staticFile(name)} />` from `remotion`, which waits for the image
  before the frame is drawn. A plain `<img>` can render blank.
- Reference only files named in the props, or files of your own template folder.

## Audio

- The voice: `<Voiceover props={props} />` from the kit, once, at the top level.
- Music and sound effects are files in your template's `audio/` folder, made with the
  `make_music` and `make_sound` tools. Import them and hand them to the kit:

```tsx
import bed_audio from "./audio/bed.mp3";
import hit_audio from "./audio/hit.mp3";
import { Music, Sfx } from "@vmp/video-kit";

<Music src={bed_audio} props={props} />
<Sfx src={hit_audio} at={payoffSeconds} volume={0.5} />
```

- `Music` loops, ducks under the voice and fades at both ends by itself. Do not add your own
  volume animation on top.
- Read the `sound-design` skill before adding any sound.

## Before saying it works

- `render_preview` compiles the template: a failure tells you the line. Fix it before
  anything else.
- Look at the stills. Code that compiles can still draw an empty scene.
- Preview with a real video's `video_id` once one exists: real scripts are longer and
  stranger than sample text.
