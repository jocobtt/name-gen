export const dynamic = "force-dynamic";

export async function POST(req: Request) {
  const apiUrl = process.env.API_URL ?? "http://localhost:8000";

  function errEvent(message: string): Response {
    return new Response(
      `data: ${JSON.stringify({ type: "error", message })}\n\n`,
      { status: 200, headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" } }
    );
  }

  let body: unknown;
  try {
    body = await req.json();
  } catch {
    return errEvent("Invalid request body");
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${apiUrl}/smart_generator_stream`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return errEvent(`API unreachable (${apiUrl}): ${msg}`);
  }

  if (!upstream.ok) {
    const text = await upstream.text().catch(() => upstream.statusText);
    return errEvent(`API error ${upstream.status}: ${text}`);
  }

  return new Response(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      "X-Accel-Buffering": "no",
    },
  });
}
