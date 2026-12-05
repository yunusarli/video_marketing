"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/feedback";
import { TextAreaField, TextField } from "@/components/ui/field";
import { ApiError, type ProjectInput } from "@/lib/api";

const blank: ProjectInput = {
  name: "",
  category: "",
  website_url: "",
  play_store_url: "",
  app_store_url: "",
  notes: "",
};

/**
 * The app's details, used to create a project and to edit one.
 * `onSubmit` saves; a rejected promise is shown as the form's error.
 */
export function ProjectForm({
  initial,
  submitLabel,
  savedMessage,
  resetOnSuccess = false,
  onSubmit,
}: {
  initial?: Partial<ProjectInput>;
  submitLabel: string;
  /** Shown briefly after a successful save. */
  savedMessage?: string;
  /** Clear the fields after saving (for the "new project" form). */
  resetOnSuccess?: boolean;
  onSubmit: (values: ProjectInput) => Promise<unknown>;
}) {
  // Only the six editable fields: `initial` may be a whole project.
  const [values, setValues] = useState<ProjectInput>(() => ({
    name: initial?.name ?? "",
    category: initial?.category ?? "",
    website_url: initial?.website_url ?? "",
    play_store_url: initial?.play_store_url ?? "",
    app_store_url: initial?.app_store_url ?? "",
    notes: initial?.notes ?? "",
  }));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [nameError, setNameError] = useState("");
  const [saved, setSaved] = useState(false);

  const bind = (field: keyof ProjectInput) => ({
    name: field,
    value: values[field],
    onChange: (event: { target: { value: string } }) => {
      setSaved(false);
      setValues((current) => ({ ...current, [field]: event.target.value }));
    },
  });

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSaved(false);
    if (!values.name.trim()) {
      setNameError("Give the project a name.");
      return;
    }
    setNameError("");
    setBusy(true);
    try {
      await onSubmit({ ...values, name: values.name.trim() });
      setSaved(true);
      if (resetOnSuccess) setValues({ ...blank });
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "The project could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2" noValidate>
      <TextField
        label="Name"
        placeholder="Amora AI dating"
        required
        error={nameError}
        {...bind("name")}
      />
      <TextField label="Category" optional placeholder="Dating" {...bind("category")} />
      <TextField
        label="Website"
        optional
        type="url"
        inputMode="url"
        placeholder="https://"
        className="sm:col-span-2"
        {...bind("website_url")}
      />
      <TextField
        label="Google Play link"
        optional
        type="url"
        inputMode="url"
        placeholder="https://play.google.com/store/apps/details?id=…"
        {...bind("play_store_url")}
      />
      <TextField
        label="App Store link"
        optional
        type="url"
        inputMode="url"
        placeholder="https://apps.apple.com/app/…"
        {...bind("app_store_url")}
      />
      <TextAreaField
        label="Notes"
        optional
        rows={4}
        hint="Anything else the agents should know: who it is for, what makes it different, what to avoid."
        className="sm:col-span-2"
        {...bind("notes")}
      />
      {error && (
        <Alert tone="danger" className="sm:col-span-2">
          {error}
        </Alert>
      )}
      <div className="flex items-center gap-3 sm:col-span-2">
        <Button type="submit" variant="primary" busy={busy}>
          {submitLabel}
        </Button>
        <span role="status" className="text-xs text-success">
          {saved && savedMessage}
        </span>
      </div>
    </form>
  );
}
