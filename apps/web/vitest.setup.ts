import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

import { resetNavigation } from "./src/test/navigation";

vi.mock("next/navigation", async () => (await import("./src/test/navigation")).navigationMock);

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  resetNavigation();
});

// jsdom does not implement these; components call them for scrolling.
// (Tests of server code run in the node environment, where there is no Element.)
if (typeof Element !== "undefined") {
  Element.prototype.scrollTo = function scrollTo() {};
  Element.prototype.scrollIntoView = function scrollIntoView() {};
}
