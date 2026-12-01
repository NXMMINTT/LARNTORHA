import { describe, expect, it } from "vitest";

import { pickClientIp } from "@/lib/clientIp";

describe("pickClientIp (code review S3)", () => {
  it("uses the address the load balancer appended, not one the browser sent", () => {
    expect(pickClientIp("6.6.6.6, 203.0.113.9", null)).toBe("203.0.113.9");
    expect(pickClientIp("203.0.113.9", null)).toBe("203.0.113.9");
  });
  it("falls back to x-real-ip, then nothing", () => {
    expect(pickClientIp(null, "198.51.100.1")).toBe("198.51.100.1");
    expect(pickClientIp(" , ", null)).toBeNull();
  });
});
