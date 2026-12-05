import type { ReactNode } from "react";

import { humanize, isRecord } from "@/lib/utils";

/**
 * Renders the structured project profile the intake agent saves.
 *
 * The profile is free-form JSON (the API types it as an object with unknown values), so this
 * renders by shape rather than by a fixed schema: text as paragraphs, lists as bullets, colors as
 * swatches, nested objects as nested groups. Known keys come first, in a sensible reading order;
 * anything else the agent adds still shows up below them.
 */
const ORDER = [
  "summary",
  "category",
  "audience",
  "problem_solved",
  "features",
  "selling_points",
  "tone",
  "pricing",
  "brand",
  "competitors",
  "things_to_avoid",
];

/** Keys worth the full width of the grid. */
const WIDE = new Set(["summary", "features", "selling_points", "brand"]);

const HEX = /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b/i;
const FUNCTIONAL = /^(?:rgb|hsl|oklch|oklab|lab|lch)a?\([^()]+\)$/i;

/** The CSS color inside a value like "#FF6B6B" or "Coral (#FF6B6B)", if there is one. */
export function cssColorOf(value: string): string | null {
  const text = value.trim();
  if (FUNCTIONAL.test(text)) return text;
  return HEX.exec(text)?.[0] ?? null;
}

function isEmpty(value: unknown): boolean {
  if (value === null || value === undefined) return true;
  if (typeof value === "string") return value.trim() === "";
  if (Array.isArray(value)) return value.length === 0;
  if (isRecord(value)) return Object.values(value).every(isEmpty);
  return false;
}

export function isProfileEmpty(profile: Record<string, unknown>): boolean {
  return isEmpty(profile);
}

function sortedEntries(record: Record<string, unknown>): [string, unknown][] {
  const rank = (key: string) => {
    const index = ORDER.indexOf(key);
    return index === -1 ? ORDER.length : index;
  };
  return Object.entries(record)
    .filter(([, value]) => !isEmpty(value))
    .sort(([a], [b]) => rank(a) - rank(b));
}

function Swatches({ colors }: { colors: string[] }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {colors.map((color, index) => {
        const css = cssColorOf(color);
        return (
          <li
            key={`${index}:${color}`}
            className="flex items-center gap-2 rounded-md border border-line py-1 pr-2.5 pl-1"
          >
            {css && (
              <span
                data-testid="swatch"
                aria-hidden
                className="size-6 rounded border border-ink/10"
                style={{ backgroundColor: css }}
              />
            )}
            <span className="font-mono text-xs text-ink-2">{color}</span>
          </li>
        );
      })}
    </ul>
  );
}

function Text({ children }: { children: string }) {
  if (/^https?:\/\/\S+$/i.test(children.trim())) {
    return (
      <a
        href={children.trim()}
        target="_blank"
        rel="noopener noreferrer"
        className="break-all text-accent-ink underline underline-offset-2"
      >
        {children.trim()}
      </a>
    );
  }
  return <p className="whitespace-pre-wrap">{children}</p>;
}

function Value({ name, value }: { name: string; value: unknown }): ReactNode {
  if (typeof value === "string") {
    return /colou?r/i.test(name) && cssColorOf(value) ? (
      <Swatches colors={[value]} />
    ) : (
      <Text>{value}</Text>
    );
  }
  if (typeof value === "number" || typeof value === "boolean") return <p>{String(value)}</p>;
  if (Array.isArray(value)) {
    const items = value.filter((item) => !isEmpty(item));
    const strings = items.filter((item): item is string => typeof item === "string");
    if (strings.length === items.length && /colou?r|palette/i.test(name)) {
      return <Swatches colors={strings} />;
    }
    return (
      <ul className="list-disc space-y-1 pl-4 marker:text-ink-3">
        {items.map((item, index) => (
          <li key={index}>
            {typeof item === "string" ? item : <Value name={name} value={item} />}
          </li>
        ))}
      </ul>
    );
  }
  if (isRecord(value)) {
    return (
      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
        {sortedEntries(value).map(([key, inner]) => (
          <div key={key} className={Array.isArray(inner) || isRecord(inner) ? "sm:col-span-2" : ""}>
            <dt className="mb-1 text-xs text-ink-3">{humanize(key)}</dt>
            <dd className="text-sm text-ink">
              <Value name={key} value={inner} />
            </dd>
          </div>
        ))}
      </dl>
    );
  }
  return null;
}

export function ProfileView({ profile }: { profile: Record<string, unknown> }) {
  return (
    <dl className="grid gap-x-8 gap-y-5 md:grid-cols-2">
      {sortedEntries(profile).map(([key, value]) => (
        <div key={key} className={WIDE.has(key) ? "md:col-span-2" : ""}>
          <dt className="mb-1 text-2xs font-semibold tracking-wider text-ink-3 uppercase">
            {humanize(key)}
          </dt>
          <dd className="text-sm leading-relaxed text-ink">
            <Value name={key} value={value} />
          </dd>
        </div>
      ))}
    </dl>
  );
}
