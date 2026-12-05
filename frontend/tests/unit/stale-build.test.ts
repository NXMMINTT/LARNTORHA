import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { isStaleBuild, reloadOnStale } from "@/lib/staleBuild";

const STALE = new Error(
  'Server Action "7ec37beba57c2c24d1ce3e25ad7266a4790c61cf5c" was not found on the server. \nRead more: https://nextjs.org/docs/messages/failed-to-find-server-action',
);

describe("stale build guard", () => {
  let reload: ReturnType<typeof vi.fn>;
  beforeEach(() => {
    reload = vi.fn();
    const store = new Map<string, string>();
    vi.stubGlobal("window", { location: { reload } });
    vi.stubGlobal("sessionStorage", {
      getItem: (k: string) => store.get(k) ?? null,
      setItem: (k: string, v: string) => void store.set(k, v),
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("recognises only the missing Server Action error", () => {
    expect(isStaleBuild(STALE)).toBe(true);
    expect(isStaleBuild(new Error("fetch failed"))).toBe(false);
    expect(isStaleBuild("was not found on the server")).toBe(false);
  });

  it("reloads once on a stale build and still throws", async () => {
    const act = reloadOnStale(async () => {
      throw STALE;
    });
    await expect(act()).rejects.toBe(STALE);
    await expect(act()).rejects.toBe(STALE); // within 30 s: no second reload
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("passes results and other errors through without reloading", async () => {
    expect(await reloadOnStale(async (n: number) => n + 1)(1)).toBe(2);
    const boom = new Error("backend down");
    await expect(
      reloadOnStale(async () => {
        throw boom;
      })(),
    ).rejects.toBe(boom);
    expect(reload).not.toHaveBeenCalled();
  });
});
