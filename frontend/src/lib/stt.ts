/** Lines heard per speech-to-text engine (5 Dec: the test report shows which one each call used). */
export type SttCounts = { transcribe?: number; webspeech?: number };

/** The page's counters, clamped like the other client metrics (numbers only). */
export function sttCounts(raw: unknown): SttCounts {
  const out: SttCounts = {};
  for (const k of ["transcribe", "webspeech"] as const) {
    const n = (raw as Record<string, unknown> | null | undefined)?.[k];
    if (typeof n === "number" && Number.isFinite(n)) out[k] = Math.min(999, Math.max(0, Math.round(n)));
  }
  return out;
}
