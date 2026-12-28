export const runtime = "nodejs";

const parameters = {
  diagnosis: ["code"],
  drug: ["drug"],
  lab: ["code", "unit", "op", "value"],
} as const;

const headers = { "Cache-Control": "no-store" };

function reply(status: number, payload: { count: number } | { detail: string }) {
  return Response.json(payload, { status, headers });
}

function invalid() {
  return reply(422, { detail: "Check the selected query fields and try again." });
}

export async function POST(request: Request) {
  let body: unknown;
  try {
    const text = await request.text();
    if (text.length > 4096) return invalid();
    body = JSON.parse(text);
  } catch {
    return invalid();
  }
  if (!body || typeof body !== "object" || Array.isArray(body)) return invalid();
  const { kind, ...fields } = body as Record<string, unknown>;
  if (kind !== "diagnosis" && kind !== "drug" && kind !== "lab") return invalid();
  const names = parameters[kind];
  if (Object.keys(fields).length !== names.length) return invalid();

  const query = new URLSearchParams();
  for (const field of names) {
    const value = fields[field];
    if (typeof value !== "string" || value.length < 1 || value.length > 32) return invalid();
    query.set(field, value);
  }
  try {
    const origin = new URL(process.env.CLINICAFLOW_QUERY_ORIGIN ?? "http://127.0.0.1:8000");
    const local = origin.protocol === "http:" && origin.hostname === "127.0.0.1";
    const hosted = process.env.VERCEL === "1" && origin.protocol === "https:";
    if ((!local && !hosted)
      || origin.username || origin.password) {
      return reply(503, { detail: "The Query API is unavailable." });
    }
    const url = new URL("/counts/" + kind, origin);
    url.search = query.toString();
    const upstream = await fetch(url, {
      cache: "no-store", redirect: "error", signal: AbortSignal.timeout(12_000),
    });
    if (upstream.status === 403) {
      return reply(403, { detail: "Count suppressed." });
    }
    if (upstream.status === 422) return invalid();
    if (upstream.ok) {
      const data = await upstream.json();
      if (Number.isSafeInteger(data?.count) && data.count >= 10) {
        return reply(200, { count: data.count });
      }
    }
  } catch {
    // The client receives the same response for connection and upstream errors.
  }
  return reply(503, { detail: "The Query API is unavailable." });
}
