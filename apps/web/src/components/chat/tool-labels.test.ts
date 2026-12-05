import { describeTool } from "./tool-labels";

describe("describeTool", () => {
  it("words a known tool by its state", () => {
    expect(describeTool("save_project_profile", "running", {}).label).toBe(
      "Saving project profile",
    );
    expect(describeTool("save_project_profile", "done", {}).label).toBe("Saved project profile");
  });

  it("flags failed and interrupted calls", () => {
    expect(describeTool("save_hook", "error", {})).toMatchObject({
      label: "Saving hook",
      problem: "failed",
    });
    expect(describeTool("save_hook", "interrupted", {}).problem).toBe("interrupted");
  });

  it("pulls a short detail from the input", () => {
    expect(describeTool("WebFetch", "done", { url: "https://example.com/a" }).detail).toBe(
      "https://example.com/a",
    );
    expect(describeTool("WebFetch", "done", { url: 42 }).detail).toBe("");
  });

  it("makes an unknown tool's name readable and strips the MCP prefix", () => {
    expect(describeTool("mcp__vmp__rank_formats", "done", {}).label).toBe("Rank formats");
    expect(describeTool("mcp__vmp__save_hook", "done", {}).label).toBe("Saved hook");
  });

  it("lets a page override the wording", () => {
    const labels = { save_hook: { running: "Adding hook", done: "Added hook" } };
    expect(describeTool("save_hook", "done", {}, labels).label).toBe("Added hook");
  });
});
