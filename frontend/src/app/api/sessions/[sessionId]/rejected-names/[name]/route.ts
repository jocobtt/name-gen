const API = process.env.API_URL ?? "http://localhost:8000";

export async function POST(
  _req: Request,
  { params }: { params: Promise<{ sessionId: string; name: string }> }
) {
  const { sessionId, name } = await params;
  const upstream = await fetch(
    `${API}/sessions/${sessionId}/rejected-names/${encodeURIComponent(name)}`,
    { method: "POST" }
  );
  const data = await upstream.json();
  return Response.json(data, { status: upstream.status });
}

export async function DELETE(
  _req: Request,
  { params }: { params: Promise<{ sessionId: string; name: string }> }
) {
  const { sessionId, name } = await params;
  const upstream = await fetch(
    `${API}/sessions/${sessionId}/rejected-names/${encodeURIComponent(name)}`,
    { method: "DELETE" }
  );
  const data = await upstream.json();
  return Response.json(data, { status: upstream.status });
}
