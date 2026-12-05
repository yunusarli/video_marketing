"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";
import useSWR, { useSWRConfig } from "swr";

import { Button } from "@/components/ui/button";
import { Section } from "@/components/ui/card";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/feedback";
import { SelectField, TextAreaField, TextField } from "@/components/ui/field";
import { FormatActions } from "@/features/formats/format-actions";
import { CTA_STYLES, FormatBadges, ctaLabel } from "@/features/formats/format-status";
import { formatsApi, keys, profilesApi, type Format, type Profile } from "@/lib/api";
import { formatPath } from "@/lib/navigation";
import { useAction } from "@/lib/use-action";
import { humanize } from "@/lib/utils";

import { ProfileSettings } from "./profile-settings";
import { useFormats, useProfile } from "./use-profile";

interface Ids {
  projectId: string;
  profileId: string;
}

function Accounts({ profileId }: { profileId: string }) {
  const { data, error, isLoading } = useSWR(keys.accounts(profileId), () =>
    profilesApi.accounts(profileId),
  );
  return (
    <Section title="Accounts" description="Read live from upload-post.">
      {isLoading && <Spinner label="Checking accounts" />}
      {error && !data && (
        <Alert tone="danger" title="The accounts could not be checked">
          {error instanceof Error ? error.message : "Try again in a moment."}
        </Alert>
      )}
      {data && (
        <div className="flex flex-col gap-3">
          {!data.ok && (
            <Alert tone="warning" title="This profile cannot post everywhere">
              At least one account is not connected or needs reconnecting. Fix it in upload-post
              (profile “{data.username}”); videos for that platform fail until then.
            </Alert>
          )}
          <ul className="flex flex-col gap-2">
            {data.accounts.map((account) => (
              <li key={account.platform} className="flex items-center gap-2 text-sm">
                <span className="w-24 font-medium text-ink">{humanize(account.platform)}</span>
                <span className="min-w-0 flex-1 truncate text-ink-2">
                  {account.handle ? `@${account.handle}` : "–"}
                </span>
                {!account.connected ? (
                  <Badge tone="danger">Not connected</Badge>
                ) : account.reauth_required ? (
                  <Badge tone="warning">Reconnect needed</Badge>
                ) : (
                  <Badge tone="success">Connected</Badge>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </Section>
  );
}

function Posting({ profile, onChanged }: { profile: Profile; onChanged: (p: Profile) => unknown }) {
  const action = useAction();
  const toggle = () =>
    action.run("toggle", async () => {
      const call = profile.paused ? profilesApi.resume : profilesApi.pause;
      await onChanged(await call(profile.id));
    });
  return (
    <Section
      title="Posting"
      actions={
        <Button size="sm" busy={action.busy === "toggle"} onClick={toggle}>
          {profile.paused ? "Resume posting" : "Pause posting"}
        </Button>
      }
    >
      <p className="text-sm text-ink-2">
        {profile.paused
          ? "Posting is paused. No videos are produced or posted for this profile until you resume."
          : `Posting is on: ${profile.posts_per_day === 1 ? "1 video" : `${profile.posts_per_day} videos`} a day at ${profile.post_times.join(", ")} (${profile.timezone}).`}
      </p>
      {action.error && (
        <Alert tone="danger" className="mt-3">
          {action.error}
        </Alert>
      )}
    </Section>
  );
}

function NewFormatForm({ profileId, onCreated }: { profileId: string; onCreated: () => unknown }) {
  const blank = { name: "", description: "", cta: "caption", isTest: false };
  const [values, setValues] = useState(blank);
  const [nameError, setNameError] = useState("");
  const action = useAction("The format could not be created.");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!values.name.trim()) {
      setNameError("Give the format a name.");
      return;
    }
    setNameError("");
    await action.run("create", async () => {
      await formatsApi.create(profileId, {
        name: values.name.trim(),
        description: values.description.trim(),
        cta_style: values.cta,
        is_test: values.isTest,
      });
      setValues(blank);
      await onCreated();
    });
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
      <TextField
        label="Name"
        name="name"
        required
        placeholder="Storytime"
        error={nameError}
        value={values.name}
        onChange={(event) => setValues({ ...values, name: event.target.value })}
      />
      <TextAreaField
        label="Description"
        optional
        name="description"
        rows={3}
        hint="What a video of this format looks like. You shape the details with the video agent."
        value={values.description}
        onChange={(event) => setValues({ ...values, description: event.target.value })}
      />
      <SelectField
        label="Call to action"
        name="cta_style"
        hint="How a video points to the app."
        value={values.cta}
        onChange={(event) => setValues({ ...values, cta: event.target.value })}
      >
        {CTA_STYLES.map((style) => (
          <option key={style.value} value={style.value}>
            {style.label}
          </option>
        ))}
      </SelectField>
      <label className="flex items-start gap-2 text-sm text-ink">
        <input
          type="checkbox"
          name="is_test"
          className="mt-0.5"
          checked={values.isTest}
          onChange={(event) => setValues({ ...values, isTest: event.target.checked })}
        />
        <span>
          Test format
          <span className="block text-xs text-ink-3">
            Posts only in the test slots, next to the normal formats.
          </span>
        </span>
      </label>
      {action.error && <Alert tone="danger">{action.error}</Alert>}
      <div>
        <Button type="submit" variant="primary" busy={action.busy === "create"}>
          Create format
        </Button>
      </div>
    </form>
  );
}

function FormatRow({
  projectId,
  format,
  onChanged,
}: {
  projectId: string;
  format: Format;
  onChanged: () => unknown;
}) {
  return (
    <li aria-label={format.name} className="flex flex-col gap-2 px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Link
          href={formatPath(projectId, format.profile_id, format.id)}
          className="text-sm font-medium text-ink underline-offset-2 hover:underline"
        >
          {format.name}
        </Link>
        <FormatBadges format={format} />
        <span className="text-xs text-ink-3">Call to action: {ctaLabel(format.cta_style)}</span>
      </div>
      {format.description && <p className="text-sm text-ink-2">{format.description}</p>}
      <FormatActions format={format} onChanged={onChanged} />
    </li>
  );
}

/** A profile's index page: its formats, account status, posting switch and settings. */
export function ProfileFormats({ projectId, profileId }: Ids) {
  const { mutate } = useSWRConfig();
  const { data: profile } = useProfile(profileId);
  const { data: formats, error, isLoading, mutate: reloadFormats } = useFormats(profileId);

  const formatsChanged = async () => {
    await reloadFormats();
    void mutate(keys.dashboard);
    void mutate(keys.approvals);
  };
  const profileChanged = async (updated: Profile) => {
    await mutate(keys.profile(profileId), updated, { revalidate: false });
    void mutate(keys.profiles(projectId));
    void mutate(keys.schedule(profileId));
    void mutate(keys.dashboard);
  };

  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_26rem]">
      <div className="flex min-w-0 flex-col gap-5">
        <Section
          title="Formats"
          description="A format is a repeatable kind of video. Live formats post on their own."
          bodyClassName="p-0"
        >
          {isLoading && <Spinner label="Loading formats" className="p-4" />}
          {error && !formats && (
            <Alert tone="danger" className="m-4">
              {error instanceof Error ? error.message : "The formats could not be loaded."}
            </Alert>
          )}
          {formats?.length === 0 && (
            <EmptyState title="No formats yet" className="m-4">
              Create one by hand with the form on this page, or ask the format research agent to
              propose some.
            </EmptyState>
          )}
          {formats && formats.length > 0 && (
            <ul className="divide-y divide-line">
              {formats.map((format) => (
                <FormatRow
                  key={format.id}
                  projectId={projectId}
                  format={format}
                  onChanged={formatsChanged}
                />
              ))}
            </ul>
          )}
        </Section>

        <Section
          title="New format"
          description="Starts with a starter template that you shape with the video agent."
        >
          <NewFormatForm profileId={profileId} onCreated={formatsChanged} />
        </Section>
      </div>

      <div className="flex min-w-0 flex-col gap-5">
        <Accounts profileId={profileId} />
        {profile && <Posting profile={profile} onChanged={profileChanged} />}
        {profile && (
          <Section title="Posting settings">
            <ProfileSettings profile={profile} onSaved={profileChanged} />
          </Section>
        )}
      </div>
    </div>
  );
}
