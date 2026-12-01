import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));
vi.mock("@/lib/api", () => ({
  getMe: vi.fn(),
  isDemoMode: vi.fn(),
  resetDemo: vi.fn(),
}));

import { resetDemoAction } from "@/app/demo/actions";
import { getMe, isDemoMode, resetDemo } from "@/lib/api";

beforeEach(() => vi.resetAllMocks());

const me = (id: string) =>
  ({ id, name: "x", tambon: "x", referral_code: "x", line_linked: false, line_link_code: null }) as Awaited<
    ReturnType<typeof getMe>
  >;

// Code review S1: only the demo อสม. session may reset the demo data.
describe("demo reset authorization", () => {
  it("resets for the demo อสม.", async () => {
    vi.mocked(isDemoMode).mockReturnValue(true);
    vi.mocked(getMe).mockResolvedValue(me("osm_0000000000000000demo"));
    await resetDemoAction();
    expect(resetDemo).toHaveBeenCalledOnce();
  });

  it("does nothing for another อสม. or without a valid session", async () => {
    vi.mocked(isDemoMode).mockReturnValue(true);
    vi.mocked(getMe).mockResolvedValue(me("osm_tester123"));
    await resetDemoAction();
    vi.mocked(getMe).mockRejectedValue(new Error("NEXT_REDIRECT"));
    await resetDemoAction();
    expect(resetDemo).not.toHaveBeenCalled();
  });
});
