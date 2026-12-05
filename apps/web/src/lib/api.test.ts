import { apiError, json, mockApi, noContent } from "@/test/mock-api";

import * as apiModule from "./api";
import { ApiError, errorMessage, projectsApi, readCount, safeNextPath } from "./api";

describe("errorMessage", () => {
  it("reads FastAPI's string detail", () => {
    expect(errorMessage({ detail: "Project not found" })).toBe("Project not found");
  });

  it("joins validation errors, naming the field", () => {
    const body = {
      detail: [
        { loc: ["body", "name"], msg: "Value error, name must not be blank", type: "value_error" },
        { loc: ["body", "role"], msg: "Field required", type: "missing" },
      ],
    };
    expect(errorMessage(body)).toBe(
      "name: Value error, name must not be blank; role: Field required",
    );
  });

  it("falls back when the body says nothing useful", () => {
    expect(errorMessage(undefined, "Nope")).toBe("Nope");
    expect(errorMessage({ detail: [] }, "Nope")).toBe("Nope");
  });
});

describe("safeNextPath", () => {
  it.each([
    ["/projects/p1/assets?x=1", "/projects/p1/assets?x=1"],
    [undefined, "/projects"],
    ["", "/projects"],
    ["https://evil.example", "/projects"],
    ["//evil.example", "/projects"],
    ["/\\evil.example", "/projects"],
    ["/login?next=/login", "/projects"],
  ])("%s → %s", (input, expected) => {
    expect(safeNextPath(input)).toBe(expected);
  });
});

describe("readCount", () => {
  it("accepts {count: number} and nothing else", () => {
    expect(readCount({ count: 3 })).toBe(3);
    expect(readCount({ count: "3" })).toBe(0);
    expect(readCount(null)).toBe(0);
  });
});

describe("api client", () => {
  it("returns typed data on success and sends same-origin credentials", async () => {
    const api = mockApi({ "GET /api/projects": [{ id: "p1", name: "Amora" }] });
    await expect(projectsApi.list()).resolves.toEqual([{ id: "p1", name: "Amora" }]);
    const request = api.fetch.mock.calls[0]?.[0] as Request;
    expect(new URL(request.url).origin).toBe(window.location.origin);
    expect(request.credentials).toBe("same-origin");
  });

  it("throws an ApiError carrying the status and the API's message", async () => {
    mockApi({ "GET /api/projects/p1": () => apiError(404, "Project not found") });
    const error = await projectsApi.read("p1").catch((cause: unknown) => cause);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, message: "Project not found" });
  });

  it("returns undefined for 204 answers", async () => {
    mockApi({ "POST /api/notifications/read-all": () => noContent() });
    await expect(apiModule.notificationsApi.readAll()).resolves.toBeUndefined();
  });

  it("reports an unreachable server in plain words", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    await expect(projectsApi.list()).rejects.toMatchObject({
      status: 0,
      message: expect.stringContaining("Could not reach the server"),
    });
  });

  it("sends the visitor to the login page when the session has ended", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", {
      ...window.location,
      pathname: "/projects/p1",
      search: "?tab=1",
      origin: window.location.origin,
      assign,
    });
    mockApi({ "GET /api/projects": () => apiError(401, "Not logged in") });
    await expect(projectsApi.list()).rejects.toMatchObject({ status: 401 });
    expect(assign).toHaveBeenCalledWith("/login?next=%2Fprojects%2Fp1%3Ftab%3D1");
  });

  it("does not redirect on a wrong password", async () => {
    const assign = vi.fn();
    vi.stubGlobal("location", {
      ...window.location,
      pathname: "/login",
      search: "",
      origin: window.location.origin,
      assign,
    });
    mockApi({ "POST /api/auth/login": () => json({ detail: "Wrong email or password" }, 401) });
    await expect(apiModule.authApi.login({ email: "a", password: "b" })).rejects.toMatchObject({
      message: "Wrong email or password",
    });
    expect(assign).not.toHaveBeenCalled();
  });
});
