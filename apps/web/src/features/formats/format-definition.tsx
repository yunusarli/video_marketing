import { SourceList } from "@/features/research/findings-list";
import { readDefinition } from "@/lib/api-shapes";

function Part({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="mb-0.5 text-2xs font-semibold tracking-wider text-ink-3 uppercase">{label}</dt>
      <dd className="text-sm text-ink-2">{children}</dd>
    </div>
  );
}

/** A proposed format's definition: its structure, the examples it is based on, and why. */
export function FormatDefinitionView({ definition }: { definition: unknown }) {
  const { structure, examples, why, visual_style: visualStyle } = readDefinition(definition);
  if (structure.length === 0 && examples.length === 0 && !why && !visualStyle) return null;
  return (
    <dl className="flex flex-col gap-3">
      {structure.length > 0 && (
        <Part label="Structure">
          <ol className="list-decimal space-y-0.5 pl-4 marker:text-ink-3">
            {structure.map((step, index) => (
              <li key={index}>{step}</li>
            ))}
          </ol>
        </Part>
      )}
      {why && (
        <Part label="Why it should work">
          <p className="whitespace-pre-wrap">{why}</p>
        </Part>
      )}
      {visualStyle && (
        <Part label="Visual style">
          <p className="whitespace-pre-wrap">{visualStyle}</p>
        </Part>
      )}
      {examples.length > 0 && (
        <Part label="Examples">
          <SourceList sources={examples} />
        </Part>
      )}
    </dl>
  );
}
