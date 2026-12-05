"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/feedback";
import { TextField } from "@/components/ui/field";
import { profilesApi, type Profile, type ProfilePatch } from "@/lib/api";
import { useAction } from "@/lib/use-action";

import { VoiceField } from "./voice-field";

/** "08:30, 12:00,20:15" → ["08:30", "12:00", "20:15"]. The API checks and sorts them. */
export function parseTimes(text: string): string[] {
  return text
    .split(/[,\s]+/)
    .map((part) => part.trim())
    .filter(Boolean);
}

const fromProfile = (profile: Profile) => ({
  postTimes: profile.post_times.join(", "),
  postsPerDay: String(profile.posts_per_day),
  voiceId: profile.voice_id,
  testSlotShare: String(profile.test_slot_share),
});

/**
 * Post times, posts per day, voice and test slot share of a profile. Only the fields that were
 * changed are sent: changing the posts per day alone lets the API pick matching default times.
 */
export function ProfileSettings({
  profile,
  onSaved,
}: {
  profile: Profile;
  onSaved: (updated: Profile) => unknown;
}) {
  const [values, setValues] = useState(() => fromProfile(profile));
  const [saved, setSaved] = useState(false);
  const action = useAction("The settings could not be saved.");
  const set = (field: keyof typeof values) => (event: { target: { value: string } }) => {
    setSaved(false);
    setValues((current) => ({ ...current, [field]: event.target.value }));
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaved(false);
    const before = fromProfile(profile);
    const patch: ProfilePatch = {};
    if (parseTimes(values.postTimes).join() !== parseTimes(before.postTimes).join()) {
      patch.post_times = parseTimes(values.postTimes);
    }
    if (values.postsPerDay !== before.postsPerDay) patch.posts_per_day = Number(values.postsPerDay);
    if (values.voiceId !== before.voiceId) patch.voice_id = values.voiceId;
    if (values.testSlotShare !== before.testSlotShare) {
      patch.test_slot_share = Number(values.testSlotShare);
    }
    if (Object.keys(patch).length === 0) {
      setSaved(true);
      return;
    }
    await action.run("save", async () => {
      const updated = await profilesApi.update(profile.id, patch);
      setValues(fromProfile(updated));
      await onSaved(updated);
      setSaved(true);
    });
  }

  return (
    <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" noValidate>
      <TextField
        label="Post times"
        name="post_times"
        placeholder="09:00, 18:00"
        hint={`Times of day in the profile's time zone (${profile.timezone}), separated by commas.`}
        value={values.postTimes}
        onChange={set("postTimes")}
        className="sm:col-span-2"
      />
      <TextField
        label="Posts per day"
        name="posts_per_day"
        type="number"
        min={1}
        max={6}
        hint="Between 1 and 6. Changing it alone resets the post times to the defaults."
        value={values.postsPerDay}
        onChange={set("postsPerDay")}
      />
      <TextField
        label="Test slot share"
        name="test_slot_share"
        type="number"
        min={2}
        hint="Every Nth slot goes to the test format. At least 2."
        value={values.testSlotShare}
        onChange={set("testSlotShare")}
      />
      <VoiceField
        value={values.voiceId}
        onChange={(voiceId) => {
          setSaved(false);
          setValues((current) => ({ ...current, voiceId }));
        }}
        className="sm:col-span-2"
      />
      {action.error && (
        <Alert tone="danger" className="sm:col-span-2">
          {action.error}
        </Alert>
      )}
      <div className="flex items-center gap-3 sm:col-span-2">
        <Button type="submit" variant="primary" busy={action.busy === "save"}>
          Save settings
        </Button>
        <span role="status" className="text-xs text-success">
          {saved && "Saved"}
        </span>
      </div>
    </form>
  );
}
