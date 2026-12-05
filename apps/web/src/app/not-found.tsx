import Link from "next/link";

import { buttonClass } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-3 px-4 text-center">
      <h1 className="text-xl font-semibold tracking-tight">Page not found</h1>
      <p className="text-sm text-ink-3">There is nothing at this address.</p>
      <Link href="/projects" className={buttonClass("primary")}>
        Go to projects
      </Link>
    </main>
  );
}
