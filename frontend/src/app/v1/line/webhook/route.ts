// LINE webhook on the public origin -> backend (127.0.0.1 inside the ECS task).
// The body is forwarded raw (arrayBuffer): parsing and re-serialising the JSON would change the
// bytes and the backend's x-line-signature check would fail.
export const dynamic = "force-dynamic";

export async function POST(req: Request): Promise<Response> {
  const base = process.env.BACKEND_URL;
  if (!base) return new Response("backend_not_configured", { status: 500 });
  const headers: Record<string, string> = {
    "content-type": req.headers.get("content-type") ?? "application/json",
  };
  const signature = req.headers.get("x-line-signature");
  if (signature) headers["x-line-signature"] = signature;
  const res = await fetch(`${base}/v1/line/webhook`, {
    method: "POST",
    headers,
    body: await req.arrayBuffer(),
    cache: "no-store",
  });
  return new Response(await res.arrayBuffer(), {
    status: res.status,
    headers: { "content-type": res.headers.get("content-type") ?? "application/json" },
  });
}
