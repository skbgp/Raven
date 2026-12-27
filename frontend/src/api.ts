export async function getJSON<T>(url: string): Promise<T> {
  const r = await fetch(url, { headers: { Accept: "application/json" } });
  let body: unknown = null;
  try {
    body = await r.json();
  } catch {
    body = null;
  }
  if (!r.ok) {
    const msg =
      body && typeof body === "object" && "error" in body
        ? String((body as { error: unknown }).error)
        : `request failed (${r.status})`;
    throw new Error(msg);
  }
  return body as T;
}

export async function postJSON<T>(url: string, payload: unknown): Promise<T> {
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(payload ?? {}),
  });
  let body: unknown = null;
  try {
    body = await r.json();
  } catch {
    body = null;
  }
  if (!r.ok) {
    const msg =
      body && typeof body === "object" && "error" in body
        ? String((body as { error: unknown }).error)
        : `request failed (${r.status})`;
    const err = new Error(msg) as Error & { status?: number; body?: unknown };
    err.status = r.status;
    err.body = body;
    throw err;
  }
  return body as T;
}

export function sseUrl(runId: string): string {
  return `/api/runs/${encodeURIComponent(runId)}/stream`;
}
