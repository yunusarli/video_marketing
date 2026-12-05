"use client";

import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Alert } from "@/components/ui/feedback";
import { TextField } from "@/components/ui/field";
import { ApiError, authApi, hardNavigate, safeNextPath } from "@/lib/api";

/** The owner's login. `next` is where to go afterwards; only same-site paths are honored. */
export function LoginForm({ next }: { next?: string }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await authApi.login({ email: email.trim(), password });
      // A full navigation, so the proxy sees the new session cookie.
      hardNavigate(safeNextPath(next));
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Login failed. Try again.");
      setBusy(false);
    }
  }

  return (
    <main className="flex min-h-dvh items-center justify-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-2">
          <span
            aria-hidden
            className="flex size-7 items-center justify-center rounded-md bg-accent text-sm font-bold text-on-accent"
          >
            V
          </span>
          <span className="text-sm font-semibold tracking-tight">Video Marketing</span>
        </div>
        <div className="rounded-lg border border-line bg-surface p-6 shadow-card">
          <h1 className="text-lg font-semibold tracking-tight">Log in</h1>
          <p className="mt-1 text-sm text-ink-3">Use the owner account for this workspace.</p>
          <form onSubmit={onSubmit} className="mt-5 flex flex-col gap-4">
            <TextField
              label="Email"
              type="email"
              name="email"
              autoComplete="username"
              required
              autoFocus
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
            <TextField
              label="Password"
              type="password"
              name="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
            {error && <Alert tone="danger">{error}</Alert>}
            <Button type="submit" variant="primary" busy={busy} className="w-full">
              Log in
            </Button>
          </form>
        </div>
      </div>
    </main>
  );
}
