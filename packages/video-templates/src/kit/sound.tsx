import React from "react";
import { Html5Audio, Sequence, useVideoConfig } from "remotion";
import { musicVolume, type MusicMix } from "./motion";
import type { VideoProps } from "./timing";

/**
 * A music bed under the whole video. It loops, sits under the voice, comes up in the pauses
 * and fades at both ends. `src` is an audio file of the template, imported in `index.tsx`:
 *
 *   import bed from "./audio/bed.mp3";
 *   <Music src={bed} props={props} />
 */
export const Music: React.FC<{
  src: string;
  props: VideoProps;
  mix?: MusicMix;
  /** Seconds into the file to start from. */
  startAt?: number;
}> = ({ src, props, mix, startAt = 0 }) => {
  const { fps, durationInFrames } = useVideoConfig();
  const total = durationInFrames / fps;
  return (
    <Html5Audio
      src={src}
      loop
      // The volume follows the video's clock, not the clock of each pass through the file.
      loopVolumeCurveBehavior="extend"
      trimBefore={Math.round(startAt * fps)}
      volume={(frame) => musicVolume(props.words, frame / fps, total, mix)}
    />
  );
};

/**
 * One sound effect at a moment of the video. `src` is an audio file of the template,
 * imported in `index.tsx`. Keep them few: a hit on a real payoff, not on every movement.
 */
export const Sfx: React.FC<{ src: string; at: number; volume?: number }> = ({
  src,
  at,
  volume = 0.5,
}) => {
  const { fps } = useVideoConfig();
  return (
    <Sequence from={Math.max(0, Math.round(at * fps))} layout="none">
      <Html5Audio src={src} volume={volume} />
    </Sequence>
  );
};
