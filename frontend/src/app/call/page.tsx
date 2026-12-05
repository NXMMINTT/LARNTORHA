// /call — the incoming-call screen of น้องหลาน (CLAUDE.md §00.7 phase 1).
// For now it runs in demo mode for a logged-in อสม. (like /demo) with seed data only; the LIFF
// entry for the elder ("น้องหลานโทรมา" from LINE) comes later with its own sign-in.
import { notFound } from "next/navigation";

import { CallScreen } from "@/components/call/CallScreen";
import { getDashboard, isDemoMode } from "@/lib/api";

export default async function CallPage({
  searchParams,
}: {
  searchParams: Promise<{ elder?: string }>;
}) {
  if (!isDemoMode()) notFound();
  const [{ elder }, data] = await Promise.all([searchParams, getDashboard()]);
  const elders = data.rows
    .filter((r) => !r.call_blocked)
    .map((r) => ({ id: r.elder_id, name: r.name }));
  const initial = elders.find((e) => e.id === elder)?.id ?? elders[0]?.id ?? "";
  return <CallScreen elders={elders} initialElderId={initial} />;
}
