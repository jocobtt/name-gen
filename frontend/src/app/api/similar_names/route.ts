export async function POST(req: Request) {
  const apiUrl = process.env.API_URL ?? "http://localhost:8000";

  let body: unknown;
  try {
    body = await req.json();
  } catch {
    return Response.json({ error: "Invalid request body" }, { status: 400 });
  }

  let upstream: Response;
  try {
    upstream = await fetch(`${apiUrl}/similar_names`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    return Response.json({ error: `API unreachable (${apiUrl}): ${msg}` }, { status: 502 });
  }

  let data: unknown;
  try {
    data = await upstream.json();
  } catch {
    return Response.json({ error: `API error ${upstream.status}: non-JSON response` }, { status: 502 });
  }

  return Response.json(data, { status: upstream.status });
}
