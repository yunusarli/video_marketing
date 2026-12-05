import type { ReactNode } from "react";

/** Size of a chat panel that sits next to the data its agent writes. */
export const chatPanelClass = "h-[calc(100dvh-14rem)] min-h-[26rem] xl:sticky xl:top-16";

/** An agent chat on the left, the data it works on to the right (below it on narrow screens). */
export function ChatLayout({ chat, children }: { chat: ReactNode; children: ReactNode }) {
  return (
    <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      {chat}
      <div className="flex min-w-0 flex-col gap-5">{children}</div>
    </div>
  );
}
