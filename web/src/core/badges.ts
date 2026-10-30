// What a box's badges say (ADR 0021 §7): short marks drawn in the box, each with the full
// text as its tooltip. The marks are at most two characters, so they fit fixed slots.
import type { Box } from "./types";

export type Tone = "error" | "warning" | "info" | "plain";

export interface Badge {
  key: string;
  mark: string;
  tone: Tone;
  title: string;
}

function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function counted(count: number): string {
  return count > 9 ? "9+" : String(count);
}

/** A box's badges, in a fixed order; `names` gives paths for elements the scene doesn't draw. */
export function badges(box: Box, names: Record<string, string>): Badge[] {
  const named = (ids: readonly string[]) => ids.map((id) => names[id] ?? id).join(", ");
  const found: Badge[] = [];
  const findings = box.badges.findings ?? {};
  for (const tone of ["error", "warning", "info"] as const) {
    const count = findings[tone] ?? 0;
    if (count > 0) {
      const word = tone === "info" ? "info finding" : tone;
      found.push({ key: tone, mark: counted(count), tone, title: plural(count, word) });
    }
  }
  const status = box.badges.lifecycle_status;
  if (status !== undefined) {
    found.push({ key: "status", mark: status.slice(0, 1).toUpperCase(), tone: "plain", title: status });
  }
  const templates = box.badges.templates ?? [];
  if (templates.length > 0) {
    found.push({ key: "templates", mark: "T", tone: "plain", title: `follows ${templates.join(", ")}` });
  }
  const requirements = box.badges.requirements ?? 0;
  if (requirements > 0) {
    const title = `satisfies ${plural(requirements, "requirement")}`;
    found.push({ key: "requirements", mark: `R${counted(requirements)}`.slice(0, 2), tone: "plain", title });
  }
  const elsewhere = box.badges.elsewhere ?? [];
  if (elsewhere.length > 0) {
    found.push({ key: "elsewhere", mark: "↗", tone: "plain", title: `also inside ${named(elsewhere)}` });
  }
  const alsoIn = box.badges.also_in ?? [];
  if (alsoIn.length > 0) {
    const title = `drawn in one parent only; also in ${named(alsoIn)}`;
    found.push({ key: "also_in", mark: "⧉", tone: "warning", title });
  }
  return found;
}
