import { render, type RenderOptions } from "@testing-library/react";
import type { ReactElement, ReactNode } from "react";
import { SWRConfig } from "swr";

/** Renders with a fresh SWR cache, so one test's responses never leak into the next. */
export function renderApp(ui: ReactElement, options?: RenderOptions) {
  function Wrapper({ children }: { children: ReactNode }) {
    return (
      <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0, errorRetryCount: 0 }}>
        {children}
      </SWRConfig>
    );
  }
  return render(ui, { wrapper: Wrapper, ...options });
}
