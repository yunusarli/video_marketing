"use client";

import { SelectField } from "@/components/ui/field";

import { useVoices } from "./use-profile";

/** Chooser for the profile's narration voice. The list comes from our API (GET /api/voices). */
export function VoiceField({
  value,
  onChange,
  className,
}: {
  value: string;
  onChange: (voiceId: string) => void;
  className?: string;
}) {
  const { data: voices, error } = useVoices();
  const known = voices?.some((voice) => voice.voice_id === value);
  return (
    <SelectField
      label="Voice"
      optional
      name="voice_id"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      hint={
        error
          ? "The voices could not be loaded. You can choose one later."
          : "The narration voice for this profile's videos."
      }
      className={className}
    >
      <option value="">No voice chosen</option>
      {/* Keep a saved voice selectable while the list is loading or no longer has it. */}
      {value && !known && (
        <option value={value}>{voices ? "Unknown voice" : "Current voice"}</option>
      )}
      {voices?.map((voice) => (
        <option key={voice.voice_id} value={voice.voice_id}>
          {voice.name}
        </option>
      ))}
    </SelectField>
  );
}
