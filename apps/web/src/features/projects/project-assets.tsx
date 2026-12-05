"use client";

import { Trash2, Upload } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import useSWR from "swr";

import { Button } from "@/components/ui/button";
import { Section } from "@/components/ui/card";
import { Alert, Badge, EmptyState, Spinner } from "@/components/ui/feedback";
import { SelectField, TextField, controlClass } from "@/components/ui/field";
import { ApiError, assetsApi, keys, type Asset } from "@/lib/api";
import { cn, formatBytes } from "@/lib/utils";

const ACCEPT = "image/png,image/jpeg,image/webp";

/** Screenshots and logos of one project: upload, browse, delete. */
export function ProjectAssets({ projectId }: { projectId: string }) {
  const {
    data: assets,
    error,
    isLoading,
    mutate,
  } = useSWR(keys.assets(projectId), () => assetsApi.list(projectId));

  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
      <Section
        title="Assets"
        description={
          assets
            ? `${assets.length} ${assets.length === 1 ? "file" : "files"}, shared by every profile of this project`
            : undefined
        }
      >
        {isLoading && <Spinner label="Loading assets" />}
        {error && (
          <Alert tone="danger">
            {error instanceof Error ? error.message : "Assets could not be loaded."}
          </Alert>
        )}
        {assets?.length === 0 && (
          <EmptyState title="No screenshots yet">
            Upload the app&apos;s screenshots and logo. The video agent uses them in the videos.
          </EmptyState>
        )}
        {assets && assets.length > 0 && (
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
            {assets.map((asset) => (
              <li key={asset.id}>
                <AssetCard projectId={projectId} asset={asset} onDeleted={() => mutate()} />
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Upload" description="PNG, JPEG or WebP.">
        <UploadForm projectId={projectId} onUploaded={() => mutate()} />
      </Section>
    </div>
  );
}

function UploadForm({ projectId, onUploaded }: { projectId: string; onUploaded: () => unknown }) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [kind, setKind] = useState("screenshot");
  const [caption, setCaption] = useState("");
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const [done, setDone] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (files.length === 0) {
      setErrors(["Choose at least one image."]);
      return;
    }
    setBusy(true);
    setErrors([]);
    setDone("");
    const failed: string[] = [];
    let uploaded = 0;
    // One request per file: the API takes a single file, and one bad file should not sink the rest.
    for (const file of files) {
      try {
        await assetsApi.upload(projectId, { file, kind, caption: caption.trim() });
        uploaded += 1;
      } catch (cause) {
        const reason = cause instanceof ApiError ? cause.message : "upload failed";
        failed.push(`${file.name}: ${reason}`);
      }
    }
    setBusy(false);
    setErrors(failed);
    if (uploaded > 0) {
      setDone(`Uploaded ${uploaded} ${uploaded === 1 ? "file" : "files"}.`);
      setFiles([]);
      setCaption("");
      if (fileRef.current) fileRef.current.value = "";
      await onUploaded();
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <label htmlFor="asset-files" className="text-xs font-medium text-ink-2">
          Images
        </label>
        <input
          id="asset-files"
          ref={fileRef}
          type="file"
          accept={ACCEPT}
          multiple
          aria-describedby="asset-files-hint"
          onChange={(event) => {
            setFiles(Array.from(event.target.files ?? []));
            setDone("");
          }}
          className={cn(
            controlClass,
            "h-auto cursor-pointer p-1.5 text-xs file:mr-3 file:cursor-pointer file:rounded file:border-0 file:bg-subtle file:px-2.5 file:py-1.5 file:text-xs file:font-medium file:text-ink",
          )}
        />
        <p id="asset-files-hint" className="text-xs text-ink-3">
          You can choose several at once.
        </p>
      </div>
      <SelectField label="Kind" value={kind} onChange={(event) => setKind(event.target.value)}>
        <option value="screenshot">Screenshot</option>
        <option value="logo">Logo</option>
      </SelectField>
      <TextField
        label="Caption"
        optional
        value={caption}
        onChange={(event) => setCaption(event.target.value)}
        placeholder="Chat screen with the AI coach"
        hint="What the image shows. Applied to every file in this upload."
      />
      {errors.length > 0 && (
        <Alert tone="danger" title={errors.length === 1 ? undefined : "Some files failed"}>
          <ul>
            {errors.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        </Alert>
      )}
      <div className="flex items-center gap-3">
        <Button type="submit" variant="primary" busy={busy}>
          {!busy && <Upload aria-hidden className="size-4" />}
          Upload
        </Button>
        <span role="status" className="text-xs text-success">
          {done}
        </span>
      </div>
    </form>
  );
}

function AssetCard({
  projectId,
  asset,
  onDeleted,
}: {
  projectId: string;
  asset: Asset;
  onDeleted: () => unknown;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const name = asset.caption || asset.filename;

  async function remove() {
    setBusy(true);
    setError("");
    try {
      await assetsApi.remove(projectId, asset.id);
      await onDeleted();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Could not delete the file.");
      setBusy(false);
      setConfirming(false);
    }
  }

  return (
    <figure className="flex h-full flex-col overflow-hidden rounded-md border border-line bg-surface">
      <a
        href={asset.url}
        target="_blank"
        rel="noopener noreferrer"
        className="block bg-subtle focus-visible:-outline-offset-2"
        aria-label={`Open ${name} at full size`}
      >
        {/* Signed, expiring URLs from our own storage: next/image would only get in the way. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={asset.url}
          alt={asset.caption || `${asset.kind}: ${asset.filename}`}
          loading="lazy"
          className="aspect-[3/4] w-full object-contain"
        />
      </a>
      <figcaption className="flex flex-1 flex-col gap-1.5 border-t border-line p-2.5">
        <div className="flex items-start justify-between gap-2">
          <p className="line-clamp-2 text-xs font-medium text-ink">{name}</p>
          <Badge tone={asset.kind === "logo" ? "accent" : "neutral"}>{asset.kind}</Badge>
        </div>
        <p className="truncate text-2xs text-ink-3" title={asset.filename}>
          {asset.filename} · {formatBytes(asset.size)}
        </p>
        {error && <p className="text-2xs text-danger">{error}</p>}
        <div className="mt-auto flex gap-1.5 pt-1">
          {confirming ? (
            <>
              <Button size="sm" variant="danger" busy={busy} onClick={remove}>
                Confirm delete
              </Button>
              <Button
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() => setConfirming(false)}
              >
                Cancel
              </Button>
            </>
          ) : (
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setConfirming(true)}
              aria-label={`Delete ${name}`}
            >
              <Trash2 aria-hidden className="size-3.5" />
              Delete
            </Button>
          )}
        </div>
      </figcaption>
    </figure>
  );
}
