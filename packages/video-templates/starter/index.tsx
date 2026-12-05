/**
 * Starter template. Every new format begins as a copy of this folder, and the video agent
 * rewrites it to fit the format.
 *
 * Rules for a template:
 * - Call `registerVideo(Component)` once. The component gets `VideoProps` and nothing else.
 * - Import building blocks from `@vmp/video-kit`, and `remotion` for animation.
 * - Reference files with `staticFile(name)`: the voiceover and screenshots are placed in the
 *   video's public folder under the names given in the props.
 * - Keep text and key visuals inside `<SafeArea>`. Output is 1080×1920 at 30 fps.
 */
import React from "react";
import { AbsoluteFill } from "remotion";
import {
  Background,
  Captions,
  Character,
  EndCard,
  HookTitle,
  OnScreenLines,
  PhoneScreenshot,
  SafeArea,
  Voiceover,
  registerVideo,
  useTime,
  type VideoProps,
} from "@vmp/video-kit";

const HOOK_SECONDS = 2.5;

const Starter: React.FC<VideoProps> = (props) => {
  const time = useTime();
  const showCharacter = props.variant?.character !== false;
  // Show one screenshot at a time, spread evenly over the voiceover after the hook.
  const body = Math.max(props.durationSeconds - HOOK_SECONDS, 0.001);
  const shotIndex = Math.min(
    props.screenshots.length - 1,
    Math.floor(((time - HOOK_SECONDS) / body) * props.screenshots.length),
  );
  const screenshot = time >= HOOK_SECONDS ? props.screenshots[shotIndex] : undefined;

  return (
    <AbsoluteFill>
      <Background props={props} />
      <Voiceover props={props} />

      <SafeArea style={{ justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ width: "100%" }}>
          <HookTitle text={props.hook} seconds={HOOK_SECONDS} />
          <OnScreenLines props={props} />
        </div>

        <div style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
          {screenshot ? (
            <PhoneScreenshot key={screenshot} file={screenshot} height={860} />
          ) : showCharacter ? (
            <Character props={props} size={420} />
          ) : null}
        </div>

        <Captions props={props} />
      </SafeArea>

      <EndCard props={props} />
    </AbsoluteFill>
  );
};

registerVideo(Starter);
