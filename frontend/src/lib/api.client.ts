// Client-side fetcher for the reader's progress-save calls. Plain
// relative-URL fetch — the browser sends it to the same origin and the
// Next.js rewrite forwards to FastAPI. Do NOT import `next/headers`
// here; that would break the client bundle (see WebtoonViewer import
// error before the split).
export async function postProgressClient(p: {
  source_id: string;
  manga_id: number;
  chapter_id: number;
  page: number;
  total: number;
}): Promise<{ ok: boolean; is_completed: boolean }> {
  const r = await fetch('/api/progress', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(p),
  });
  if (!r.ok) {
    const j = await r.json().catch(() => ({}));
    throw new Error(j?.error?.message ?? `HTTP ${r.status}`);
  }
  return r.json() as Promise<{ ok: boolean; is_completed: boolean }>;
}
