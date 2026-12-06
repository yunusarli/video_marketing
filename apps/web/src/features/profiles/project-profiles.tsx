"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent } from "react";
import useSWR from "swr";

import { Button } from "@/components/ui/button";
import { Section } from "@/components/ui/card";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/feedback";
import { TextField } from "@/components/ui/field";
import { keys, profilesApi, type Profile } from "@/lib/api";
import { profilePath } from "@/lib/navigation";
import { useAction } from "@/lib/use-action";

import { VoiceField } from "./voice-field";

export const profileTitle = (profile: Pick<Profile, "name" | "upload_post_username">) =>
  profile.name || profile.upload_post_username;

const blank = { username: "", name: "", country: "US", postsPerDay: "1", voiceId: "" };

function AddProfileForm({ projectId, onAdded }: { projectId: string; onAdded: () => unknown }) {
  const [values, setValues] = useState(blank);
  const [usernameError, setUsernameError] = useState("");
  const action = useAction("The profile could not be added.");
  const set = (field: keyof typeof blank) => (event: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [field]: event.target.value }));

  async function submit(event: FormEvent) {
    event.preventDefault();
    const username = values.username.trim();
    if (!username) {
      setUsernameError("Type the profile's upload-post username.");
      return;
    }
    setUsernameError("");
    await action.run("add", async () => {
      await profilesApi.create(projectId, {
        upload_post_username: username,
        name: values.name.trim(),
        country: values.country.trim().toUpperCase() || "US",
        posts_per_day: Number(values.postsPerDay) || 1,
        voice_id: values.voiceId,
        // The API's default; the generated type asks for it. It is edited on the profile's page.
        test_slot_share: 4,
      });
      setValues(blank);
      await onAdded();
    });
  }

  return (
    <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" noValidate>
      <TextField
        label="upload-post username"
        name="upload_post_username"
        required
        autoComplete="off"
        placeholder="amora_us"
        hint="The profile must already exist in upload-post, with its accounts connected."
        error={usernameError}
        value={values.username}
        onChange={set("username")}
        className="sm:col-span-2"
      />
      <TextField
        label="Name"
        optional
        name="name"
        placeholder="Amora US"
        value={values.name}
        onChange={set("name")}
        className="sm:col-span-2"
      />
      <TextField
        label="Country"
        name="country"
        maxLength={2}
        placeholder="US"
        hint="Two letters. Sets the time zone and the audience."
        value={values.country}
        onChange={set("country")}
      />
      <TextField
        label="Posts per day"
        name="posts_per_day"
        type="number"
        min={1}
        max={6}
        hint="Between 1 and 6."
        value={values.postsPerDay}
        onChange={set("postsPerDay")}
      />
      <VoiceField
        value={values.voiceId}
        onChange={(voiceId) => setValues((current) => ({ ...current, voiceId }))}
        className="sm:col-span-2"
      />
      {action.error && (
        <Alert tone="danger" className="sm:col-span-2">
          {action.error}
        </Alert>
      )}
      <div className="sm:col-span-2">
        <Button type="submit" variant="primary" busy={action.busy === "add"}>
          Add profile
        </Button>
      </div>
    </form>
  );
}

/** The project's profiles (one per upload-post profile) and the form to add one. */
export function ProjectProfiles({ projectId }: { projectId: string }) {
  const {
    data: profiles,
    error,
    isLoading,
    mutate,
  } = useSWR(keys.profiles(projectId), () => profilesApi.list(projectId));

  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_26rem]">
      <Section
        title="Profiles"
        description="One profile is one set of social accounts, with its own formats and schedule."
        bodyClassName="p-0"
      >
        {isLoading && <Spinner label="Loading profiles" className="p-4" />}
        {error && !profiles && (
          <Alert tone="danger" className="m-4">
            {error instanceof Error ? error.message : "The profiles could not be loaded."}
          </Alert>
        )}
        {profiles?.length === 0 && (
          <EmptyState title="No profiles yet" className="m-4">
            Create the profile in upload-post and connect its TikTok, Instagram or YouTube accounts
            there, then add it here by its username.
          </EmptyState>
        )}
        {profiles && profiles.length > 0 && (
          <ul className="divide-y divide-line">
            {profiles.map((profile) => (
              <li key={profile.id}>
                <Link
                  href={profilePath(projectId, profile.id)}
                  className="group flex items-center gap-3 px-4 py-3 hover:bg-subtle focus-visible:-outline-offset-2"
                >
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium text-ink">
                      {profileTitle(profile)}
                    </span>
                    <span className="block truncate text-xs text-ink-3">
                      @{profile.upload_post_username} · {profile.country} · {profile.timezone} ·{" "}
                      {profile.posts_per_day === 1
                        ? "1 post a day"
                        : `${profile.posts_per_day} posts a day`}
                    </span>
                  </span>
                  {profile.paused && <Badge tone="warning">Paused</Badge>}
                  <ArrowRight
                    aria-hidden
                    className="size-4 shrink-0 text-ink-3 transition-transform group-hover:translate-x-0.5"
                  />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Add a profile" description="Uses a profile that exists in upload-post.">
        <AddProfileForm projectId={projectId} onAdded={() => mutate()} />
      </Section>
    </div>
  );
}
