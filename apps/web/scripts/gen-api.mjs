// Regenerates openapi.json and src/lib/api-types.ts from the backend's OpenAPI schema.
// Run with `pnpm --filter @vmp/web gen:api`. Needs `uv` and the API's dependencies (`just setup`).
import { execFileSync } from "node:child_process";
import { writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const webDir = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = resolve(webDir, "../..");
const schemaPath = resolve(webDir, "openapi.json");
const typesPath = resolve(webDir, "src/lib/api-types.ts");
const shell = process.platform === "win32";

const exportSchema = "import json;from vmp.main import app;print(json.dumps(app.openapi()))";
const raw = execFileSync("uv", ["run", "--project", "apps/api", "python", "-c", exportSchema], {
  cwd: repoRoot,
  encoding: "utf8",
  maxBuffer: 64 * 1024 * 1024,
});
// The schema is the last line that parses as JSON; anything before it is tool noise.
const line = raw
  .split(/\r?\n/)
  .reverse()
  .find((candidate) => candidate.trim().startsWith("{"));
if (!line) throw new Error("The API did not print an OpenAPI schema");
writeFileSync(schemaPath, JSON.stringify(JSON.parse(line), null, 2) + "\n");

const run = (bin, args) => execFileSync(bin, args, { cwd: webDir, stdio: "inherit", shell });
run("pnpm", ["exec", "openapi-typescript", "openapi.json", "-o", "src/lib/api-types.ts"]);
run("pnpm", ["exec", "prettier", "--write", "openapi.json", "src/lib/api-types.ts"]);
console.log(`Wrote ${schemaPath} and ${typesPath}`);
