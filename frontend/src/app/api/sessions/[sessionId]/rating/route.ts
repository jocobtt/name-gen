import type { NextRequest } from "next/server";

const API = process.env.API_URL ?? "http://localhost:8000";

export async function POST(
  req: NextRequest,
  { params }: { params: Promise<{ sessionId: string }> }
) {
  const { sessionId } = await params;
  const score = req.nextUrl.searchParams.get("score") ?? "";
  const upstream = await fetch(
    `${API}/sessions/${sessionId}/rating?score=${encodeURIComponent(score)}`,
    { method: "POST" }
  );
  const data = await upstream.json();
  return Response.json(data, { status: upstream.status });
}
