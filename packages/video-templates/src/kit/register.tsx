import React from "react";
import { Composition, registerRoot } from "remotion";
import { FPS, HEIGHT, WIDTH, totalFrames, type VideoProps } from "./timing";

export const DEFAULT_PROPS: VideoProps = {
  durationSeconds: 6,
  words: [],
  captions: [],
  mouth: [],
  hook: "Your hook goes here",
  script: "",
  onScreenText: [],
  screenshots: [],
  brand: { name: "App", colors: ["#5b5bf0", "#12122a", "#ffe14d"] },
  cta: { style: "caption", text: "" },
};

/**
 * Registers the template's component as the composition named `Video`:
 * 1080×1920 at 30 fps, as long as the voiceover plus the end card.
 */
export function registerVideo(Component: React.FC<VideoProps>): void {
  const Root: React.FC = () => (
    <Composition
      id="Video"
      component={Component as unknown as React.FC<Record<string, unknown>>}
      width={WIDTH}
      height={HEIGHT}
      fps={FPS}
      durationInFrames={totalFrames(DEFAULT_PROPS)}
      defaultProps={DEFAULT_PROPS as unknown as Record<string, unknown>}
      calculateMetadata={({ props }) => ({
        durationInFrames: totalFrames(props as unknown as VideoProps),
      })}
    />
  );
  registerRoot(Root);
}
