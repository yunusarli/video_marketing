"use client";

import { useCallback, useState } from "react";

import { ApiError } from "./api";

/**
 * Runs button actions (approve, pause, delete ...) one at a time and keeps what the page needs to
 * show: which one is running, and the API's message when one was refused (a 409, for example).
 *
 *   const action = useAction();
 *   <Button busy={action.busy === "approve"} onClick={() => action.run("approve", approve)} />
 *   {action.error && <Alert tone="danger">{action.error}</Alert>}
 */
export function useAction(fallback = "That did not work. Try again.") {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");

  const run = useCallback(
    async (name: string, action: () => Promise<unknown>): Promise<boolean> => {
      setBusy(name);
      setError("");
      try {
        await action();
        return true;
      } catch (cause) {
        setError(cause instanceof ApiError ? cause.message : fallback);
        return false;
      } finally {
        setBusy(null);
      }
    },
    [fallback],
  );

  return { busy, error, run, clearError: useCallback(() => setError(""), []) };
}
