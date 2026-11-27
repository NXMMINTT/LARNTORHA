import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/api", () => ({
  getDashboard: vi.fn(),
  getSttSession: vi.fn(),
  isDemoMode: vi.fn(),
}));

import { sttSessionAction } from "@/app/demo/actions";
import { getDashboard, getSttSession, isDemoMode } from "@/lib/api";

beforeEach(() => vi.resetAllMocks());

describe("STT session authorization", () => {
  it("does not request credentials when demo mode is off", async () => {
    vi.mocked(isDemoMode).mockReturnValue(false);
    expect(await sttSessionAction()).toEqual({ ok: false });
    expect(getDashboard).not.toHaveBeenCalled();
    expect(getSttSession).not.toHaveBeenCalled();
  });

  it("does not mint a URL when the OSM dashboard rejects the session", async () => {
    vi.mocked(isDemoMode).mockReturnValue(true);
    vi.mocked(getDashboard).mockRejectedValue(new Error("NEXT_REDIRECT"));
    expect(await sttSessionAction()).toEqual({ ok: false });
    expect(getSttSession).not.toHaveBeenCalled();
  });

  it("returns only the URL after authentication succeeds", async () => {
    vi.mocked(isDemoMode).mockReturnValue(true);
    vi.mocked(getSttSession).mockResolvedValue({
      url: "wss://example.test/session",
      sample_rate: 16000,
      expires_in: 300,
      language: "th-TH",
    });
    expect(await sttSessionAction()).toEqual({ ok: true, url: "wss://example.test/session" });
    expect(getDashboard).toHaveBeenCalledOnce();
    expect(getDashboard).toHaveBeenCalledBefore(vi.mocked(getSttSession));
  });

  it("returns a failed session for a backend error", async () => {
    vi.mocked(isDemoMode).mockReturnValue(true);
    vi.mocked(getSttSession).mockRejectedValue(new Error("503 stt_unavailable"));
    expect(await sttSessionAction()).toEqual({ ok: false });
  });
});
