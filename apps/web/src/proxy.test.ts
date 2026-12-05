// @vitest-environment node
import { NextRequest } from "next/server";

import { config, proxy } from "./proxy";

const visit = (path: string, cookie?: string) =>
  proxy(new NextRequest(`http://localhost:3000${path}`, { headers: cookie ? { cookie } : {} }));

describe("proxy", () => {
  it("sends a visitor without a session to the login page, remembering the target", () => {
    const response = visit("/projects/p1/assets?x=1");
    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe(
      "http://localhost:3000/login?next=%2Fprojects%2Fp1%2Fassets%3Fx%3D1",
    );
  });

  it("lets a visitor with a session cookie through", () => {
    const response = visit("/projects", "vmp_session=token");
    expect(response.headers.get("location")).toBeNull();
    expect(response.headers.get("x-middleware-next")).toBe("1");
  });

  it("does not run for the API, the login page, Next's files or static files", () => {
    const pattern = new RegExp(`^${config.matcher[0]}$`);
    for (const path of ["/api/projects", "/login", "/_next/static/chunk.js", "/favicon.ico"]) {
      expect(pattern.test(path), path).toBe(false);
    }
    for (const path of ["/", "/projects", "/projects/p1/intake", "/notifications"]) {
      expect(pattern.test(path), path).toBe(true);
    }
  });
});
