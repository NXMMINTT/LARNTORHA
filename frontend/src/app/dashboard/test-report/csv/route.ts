// GET /dashboard/test-report/csv?days=7 — the test report as CSV (numbers only).
// proxy.ts gates /dashboard/*; getTestReport sends the อสม. session, and the backend checks it.
import { type NextRequest } from "next/server";

import { getTestReport } from "@/lib/api";
import { toCsv } from "@/lib/testReport";

export async function GET(request: NextRequest) {
  const days = Math.min(30, Math.max(1, Number(request.nextUrl.searchParams.get("days")) || 7));
  const report = await getTestReport(days);
  const stamp = new Date().toISOString().slice(0, 10);
  return new Response(toCsv(report.rows), {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="larntorha-test-report-${stamp}.csv"`,
      "Cache-Control": "no-store",
    },
  });
}
