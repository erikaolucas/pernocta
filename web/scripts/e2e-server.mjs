// `pernocta serve` on a fresh copy of the spec example, for Playwright (ADR 0024 §2).
import { spawn } from "node:child_process";
import { cpSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const example = join(repo, "docs/spec/examples/records");
const project = mkdtempSync(join(tmpdir(), "pernocta-e2e-"));
for (const part of ["pernocta", "src"]) cpSync(join(example, part), join(project, part), { recursive: true });

const port = process.env["PERNOCTA_E2E_PORT"] ?? "18765";
const server = spawn("uv", ["run", "pernocta", "-C", project, "serve", "--port", port], {
  cwd: repo,
  stdio: "inherit",
  env: { ...process.env, PERNOCTA_PACKS_DIR: join(repo, "tests/packs/quakelog") },
});
const stop = () => server.kill("SIGTERM");
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
server.on("exit", (code) => {
  rmSync(project, { recursive: true, force: true });
  process.exit(code ?? 0);
});
