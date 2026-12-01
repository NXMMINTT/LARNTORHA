/**
 * The browser's IP for rate limits (code review S3). The load balancer APPENDS the address it
 * saw to x-forwarded-for, so only the rightmost entry is trustworthy; anything to its left was
 * sent by the browser and can be made up to dodge the login/register limits.
 */
export function pickClientIp(forwardedFor: string | null, realIp: string | null): string | null {
  const parts = (forwardedFor ?? "")
    .split(",")
    .map((p) => p.trim())
    .filter(Boolean);
  return parts.at(-1) || realIp?.trim() || null;
}
