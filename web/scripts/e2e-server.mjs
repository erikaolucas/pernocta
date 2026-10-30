// `pernocta serve` on a fresh project, for Playwright (ADR 0024 §2): the spec example, or
// with PERNOCTA_E2E_PROJECT=synthetic the 300-element project of the panning budget.
import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const kind = process.env["PERNOCTA_E2E_PROJECT"] ?? "example";
const project = join(mkdtempSync(join(tmpdir(), "pernocta-e2e-")), "repo");
const made = spawnSync("uv", ["run", "python", "tools/e2e_project.py", project, kind], {
  cwd: repo,
  stdio: "inherit",
});
if (made.status !== 0) process.exit(made.status ?? 1);

const port = process.env["PERNOCTA_E2E_PORT"] ?? "18765";
const packs = kind === "example" ? join(repo, "tests/packs/quakelog") : join(project, "packs");
const server = spawn("uv", ["run", "pernocta", "-C", project, "serve", "--port", port], {
  cwd: repo,
  stdio: "inherit",
  env: { ...process.env, PERNOCTA_PACKS_DIR: packs },
});
const stop = () => server.kill("SIGTERM");
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
server.on("exit", (code) => {
  rmSync(join(project, ".."), { recursive: true, force: true });
  process.exit(code ?? 0);
});
