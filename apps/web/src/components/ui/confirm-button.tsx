"use client";

import { useState, type ReactNode } from "react";

import { Button, type ButtonProps } from "./button";

/**
 * A button for actions that cannot be undone: the first click asks, the second one acts.
 * `confirmLabel` is the text of the second button, for example "Confirm delete".
 */
export function ConfirmButton({
  children,
  confirmLabel,
  warning,
  onConfirm,
  busy = false,
  variant = "ghost",
  confirmVariant = "danger",
  size = "sm",
  ...rest
}: Omit<ButtonProps, "onClick"> & {
  confirmLabel: string;
  /** One line shown next to the confirming button, saying what will happen. */
  warning?: ReactNode;
  confirmVariant?: ButtonProps["variant"];
  onConfirm: () => unknown;
}) {
  const [confirming, setConfirming] = useState(false);

  if (!confirming && !busy) {
    return (
      <Button variant={variant} size={size} onClick={() => setConfirming(true)} {...rest}>
        {children}
      </Button>
    );
  }
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      {warning && <span className="text-xs text-ink-2">{warning}</span>}
      <Button
        variant={confirmVariant}
        size={size}
        busy={busy}
        onClick={async () => {
          await onConfirm();
          setConfirming(false);
        }}
      >
        {confirmLabel}
      </Button>
      <Button variant="ghost" size={size} disabled={busy} onClick={() => setConfirming(false)}>
        Cancel
      </Button>
    </span>
  );
}
