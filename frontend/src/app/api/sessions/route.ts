const API = process.env.API_URL ?? "http://localhost:8000";

export async function POST() {
  const upstream = await fetch(`${API}/sessions`, { method: "POST" });
  const data = await upstream.json();
  return Response.json(data, { status: upstream.status });
}
