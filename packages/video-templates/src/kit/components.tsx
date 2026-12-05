import React from "react";
import {
  AbsoluteFill,
  Html5Audio,
  Img,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {
  SAFE_AREA,
  activeCaption,
  activeWordIndex,
  brandColor,
  contrastColor,
  endCardSeconds,
  mouthAt,
  type MouthShape,
  type VideoProps,
} from "./timing";

export const FONT =
  "'Inter', 'Segoe UI', 'Helvetica Neue', Arial, 'Noto Sans', 'Liberation Sans', sans-serif";

/** Current time in seconds. */
export function useTime(): number {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return frame / fps;
}

/** A slowly moving gradient built from the brand colors. */
export const Background: React.FC<{ props: VideoProps; dark?: boolean }> = ({ props, dark }) => {
  const time = useTime();
  const a = brandColor(props, 0, "#5b5bf0");
  const b = brandColor(props, 1, dark ? "#0d0d18" : "#12122a");
  const angle = 160 + Math.sin(time / 4) * 20;
  return (
    <AbsoluteFill style={{ background: `linear-gradient(${angle}deg, ${a} 0%, ${b} 85%)` }}>
      <AbsoluteFill
        style={{
          background:
            "radial-gradient(circle at 30% 20%, rgba(255,255,255,0.18), rgba(255,255,255,0) 55%)",
          transform: `translateY(${Math.sin(time / 3) * 40}px)`,
        }}
      />
    </AbsoluteFill>
  );
};

/** Keeps its children inside the area the platforms leave free of interface. */
export const SafeArea: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({
  children,
  style,
}) => (
  <AbsoluteFill
    style={{
      paddingTop: SAFE_AREA.top,
      paddingBottom: SAFE_AREA.bottom,
      paddingLeft: SAFE_AREA.left,
      paddingRight: SAFE_AREA.right,
      fontFamily: FONT,
      ...style,
    }}
  >
    {children}
  </AbsoluteFill>
);

/** The voiceover track, when the video has one. */
export const Voiceover: React.FC<{ props: VideoProps }> = ({ props }) =>
  props.audio ? <Html5Audio src={staticFile(props.audio)} /> : null;

/** Large opening line that springs in and leaves after `seconds`. */
export const HookTitle: React.FC<{ text: string; seconds?: number; color?: string }> = ({
  text,
  seconds = 2.5,
  color = "#ffffff",
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame, fps, config: { damping: 14 } });
  const exit = interpolate(frame, [seconds * fps - 8, seconds * fps], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  if (frame > seconds * fps) return null;
  return (
    <div
      style={{
        fontSize: text.length > 60 ? 76 : 96,
        lineHeight: 1.08,
        fontWeight: 800,
        color,
        letterSpacing: -1.5,
        textShadow: "0 6px 30px rgba(0,0,0,0.35)",
        transform: `scale(${0.85 + enter * 0.15})`,
        opacity: enter * exit,
        overflowWrap: "break-word",
      }}
    >
      {text}
    </div>
  );
};

/** Captions that follow the voiceover, highlighting the word being spoken. */
export const Captions: React.FC<{
  props: VideoProps;
  highlight?: string;
  fontSize?: number;
  style?: React.CSSProperties;
}> = ({ props, highlight, fontSize = 72, style }) => {
  const time = useTime();
  const caption = activeCaption(props.captions, time);
  if (!caption) return null;
  const active = activeWordIndex(caption, time);
  const accent = highlight ?? brandColor(props, 2, "#ffe14d");
  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        justifyContent: "center",
        // The gap must stay wider than what the spoken word gains by growing, or a long
        // word touches its neighbor and the two read as one.
        gap: "0 0.34em",
        fontSize,
        fontWeight: 800,
        lineHeight: 1.15,
        textAlign: "center",
        color: "#ffffff",
        textShadow: "0 4px 18px rgba(0,0,0,0.55), 0 0 4px rgba(0,0,0,0.6)",
        ...style,
      }}
    >
      {caption.words.map((word, i) => (
        <span
          key={`${word.start}-${i}`}
          style={{
            color: i === active ? accent : "#ffffff",
            transform: i === active ? "scale(1.04)" : "scale(1)",
            display: "inline-block",
          }}
        >
          {word.text}
        </span>
      ))}
    </div>
  );
};

/** On-screen text lines from the script, each shown during its own time span. */
export const OnScreenLines: React.FC<{ props: VideoProps; style?: React.CSSProperties }> = ({
  props,
  style,
}) => {
  const time = useTime();
  const line = props.onScreenText.find((l) => time >= l.start && time < l.end);
  if (!line) return null;
  return (
    <div
      style={{
        fontSize: 58,
        fontWeight: 700,
        color: "#ffffff",
        background: "rgba(0,0,0,0.45)",
        borderRadius: 24,
        padding: "22px 34px",
        lineHeight: 1.2,
        alignSelf: "flex-start",
        overflowWrap: "break-word",
        ...style,
      }}
    >
      {line.text}
    </div>
  );
};

/** An app screenshot inside a simple phone frame. */
export const PhoneScreenshot: React.FC<{
  file: string;
  height?: number;
  enterAt?: number;
  style?: React.CSSProperties;
}> = ({ file, height = 900, enterAt = 0, style }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const enter = spring({ frame: frame - enterAt * fps, fps, config: { damping: 16 } });
  return (
    <div
      style={{
        height,
        aspectRatio: "9 / 19.5",
        borderRadius: 54,
        padding: 14,
        background: "#0b0b0f",
        boxShadow: "0 30px 80px rgba(0,0,0,0.45)",
        transform: `translateY(${(1 - enter) * 160}px)`,
        opacity: enter,
        ...style,
      }}
    >
      <Img
        src={staticFile(file)}
        style={{ width: "100%", height: "100%", objectFit: "cover", borderRadius: 42 }}
      />
    </div>
  );
};

const MOUTHS: Record<MouthShape, { width: number; height: number; radius: string }> = {
  closed: { width: 70, height: 10, radius: "10px" },
  open: { width: 64, height: 62, radius: "40% 40% 50% 50%" },
  wide: { width: 92, height: 34, radius: "20px 20px 46px 46px" },
  round: { width: 44, height: 50, radius: "50%" },
  teeth: { width: 76, height: 24, radius: "12px" },
};

/** A simple talking character whose mouth follows the voiceover. */
export const Character: React.FC<{
  props: VideoProps;
  size?: number;
  color?: string;
  style?: React.CSSProperties;
}> = ({ props, size = 360, color, style }) => {
  const time = useTime();
  const frame = useCurrentFrame();
  const shape = mouthAt(props.mouth, time);
  const mouth = MOUTHS[shape];
  const skin = color ?? brandColor(props, 2, "#ffd9a8");
  const blink = frame % 96 < 4;
  const bob = Math.sin(time * 3) * 6;
  const scale = size / 360;
  return (
    <div
      style={{
        width: size,
        height: size,
        borderRadius: "50%",
        background: skin,
        position: "relative",
        boxShadow: "0 24px 60px rgba(0,0,0,0.35)",
        transform: `translateY(${bob}px)`,
        ...style,
      }}
    >
      {[110, 250].map((x) => (
        <div
          key={x}
          style={{
            position: "absolute",
            left: (x - 22) * scale,
            top: 130 * scale,
            width: 44 * scale,
            height: (blink ? 6 : 52) * scale,
            marginTop: (blink ? 23 : 0) * scale,
            borderRadius: "50%",
            background: "#1c1c28",
          }}
        />
      ))}
      <div
        style={{
          position: "absolute",
          left: "50%",
          top: 236 * scale,
          width: mouth.width * scale,
          height: mouth.height * scale,
          marginLeft: (-mouth.width / 2) * scale,
          marginTop: (-mouth.height / 2) * scale,
          borderRadius: mouth.radius,
          background: shape === "teeth" ? "#ffffff" : "#7a1f2b",
          border: shape === "teeth" ? `${6 * scale}px solid #7a1f2b` : "none",
          boxSizing: "border-box",
        }}
      />
    </div>
  );
};

/** Closing card with the app name and the call to action. Shown after the voiceover. */
export const EndCard: React.FC<{ props: VideoProps }> = ({ props }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const seconds = endCardSeconds(props);
  if (seconds === 0) return null;
  const startFrame = durationInFrames - seconds * fps;
  if (frame < startFrame) return null;
  const enter = spring({ frame: frame - startFrame, fps, config: { damping: 15 } });
  const background = brandColor(props, 0, "#5b5bf0");
  const text = contrastColor(background);
  return (
    <AbsoluteFill style={{ background, opacity: Math.min(1, enter * 1.4) }}>
      <SafeArea style={{ alignItems: "center", justifyContent: "center", gap: 40 }}>
        {props.brand.logo ? (
          <Img
            src={staticFile(props.brand.logo)}
            style={{ width: 260, height: 260, borderRadius: 56, objectFit: "cover" }}
          />
        ) : null}
        <div
          style={{
            fontSize: 104,
            fontWeight: 800,
            color: text,
            textAlign: "center",
            transform: `scale(${0.9 + enter * 0.1})`,
          }}
        >
          {props.brand.name}
        </div>
        <div
          style={{
            fontSize: 56,
            fontWeight: 700,
            color: background,
            background: text,
            padding: "24px 48px",
            borderRadius: 999,
            textAlign: "center",
          }}
        >
          {props.cta.text || "Link in bio"}
        </div>
      </SafeArea>
    </AbsoluteFill>
  );
};
