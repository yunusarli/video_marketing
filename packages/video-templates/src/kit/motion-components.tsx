import React from "react";
import { countTo, enter, leave, typed } from "./motion";
import { useTime } from "./components";

/**
 * Something that rises in at `from` and lifts away before `to`. Wrap every element that
 * arrives during the video in one, so nothing ever just appears.
 */
export const Rise: React.FC<{
  from: number;
  to?: number;
  distance?: number;
  seconds?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ from, to, distance = 60, seconds = 0.5, children, style }) => {
  const time = useTime();
  const arrived = enter(time, from, seconds);
  const staying = to === undefined ? 1 : leave(time, to - 0.26);
  if (time < from || staying === 0) return null;
  return (
    <div
      style={{
        opacity: arrived * staying,
        transform: `translateY(${(1 - arrived) * distance - (1 - staying) * 40}px)`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/** A number that counts between two values, with an optional prefix and suffix. */
export const Counter: React.FC<{
  from: number;
  to: number;
  start: number;
  end: number;
  prefix?: string;
  suffix?: string;
  style?: React.CSSProperties;
}> = ({ from, to, start, end, prefix = "", suffix = "", style }) => {
  const time = useTime();
  return (
    <span style={{ fontVariantNumeric: "tabular-nums", ...style }}>
      {prefix}
      {countTo(time, from, to, start, end)}
      {suffix}
    </span>
  );
};

/** Text that types itself from `start`, with a caret while it types. */
export const TypedText: React.FC<{
  text: string;
  start: number;
  charsPerSecond?: number;
  style?: React.CSSProperties;
}> = ({ text, start, charsPerSecond = 28, style }) => {
  const time = useTime();
  const shown = typed(text, time, start, charsPerSecond);
  const typing = time >= start && shown.length < text.length;
  return (
    <span style={style}>
      {shown}
      {typing ? <span style={{ opacity: 0.6 }}>|</span> : null}
    </span>
  );
};

/** A very slow push-in, so a scene that holds for a few seconds still breathes. */
export const PushIn: React.FC<{
  from: number;
  seconds: number;
  amount?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ from, seconds, amount = 0.035, children, style }) => {
  const time = useTime();
  const progress = Math.min(1, Math.max(0, (time - from) / Math.max(seconds, 0.001)));
  return (
    <div style={{ transform: `scale(${1 + amount * progress})`, ...style }}>{children}</div>
  );
};
