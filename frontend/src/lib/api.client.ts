// Client-side fetcher. Uses relative URLs so the browser sends the
// request (with the session_token cookie) to the same origin; the
// Next.js rewrite then forwards it to FastAPI. Do NOT import
// 'server-only' or 'next/headers' here — that breaks the client bundle.
import type {
  Source, Manga, Chapter, ChapterPages, LibraryEntry, Progress, CatalogSource,
} from './types';

async function clientFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
  });
  if (!r.ok) {
    const j = await r.json().catch(() => ({}));
    throw new Error(j?.error?.message ?? `HTTP ${r.status}`);
  }
  return r.json() as Promise<T>;
}

type SourcesResp = { sources: { nodes: Source[] } };
export const listSources = (p: { lang?: string; nsfw?: boolean } = {}) => {
  const q = new URLSearchParams();
  if (p.lang) q.set('lang', p.lang);
  if (p.nsfw !== undefined) q.set('nsfw', String(p.nsfw));
  const qs = q.toString();
  return clientFetch<SourcesResp>(`/api/sources${qs ? '?' + qs : ''}`);
};
export const getSource = (id: string) => clientFetch<{ source: Source }>(`/api/sources/${encodeURIComponent(id)}`);

type MangaListResp = { fetchSourceManga: { mangas: Manga[]; hasNextPage: boolean } };
export const popular = (id: string, page = 1) => clientFetch<MangaListResp>(`/api/sources/${encodeURIComponent(id)}/popular?page=${page}`);
export const latest = (id: string, page = 1) => clientFetch<MangaListResp>(`/api/sources/${encodeURIComponent(id)}/latest?page=${page}`);
export const search = (id: string, q: string, page = 1) => {
  const u = new URLSearchParams({ q, page: String(page) });
  return clientFetch<MangaListResp>(`/api/sources/${encodeURIComponent(id)}/search?${u}`);
};

type MangaDetailResp = { fetchMangaAndChapters: { manga: Manga; chapters: Chapter[] } };
export const getManga = (id: number) => clientFetch<MangaDetailResp>(`/api/manga/${id}`);
export const getChapterPages = (id: number) => clientFetch<ChapterPages>(`/api/chapter/${id}/pages`);

export const listLibrary = () => clientFetch<LibraryEntry[]>('/api/library');
export const addToLibrary = (sourceId: string, mangaId: number) =>
  clientFetch<{ ok: boolean }>(`/api/library/${encodeURIComponent(sourceId)}/${mangaId}`, { method: 'POST' });
export const removeFromLibrary = (sourceId: string, mangaId: number) =>
  clientFetch<{ ok: boolean }>(`/api/library/${encodeURIComponent(sourceId)}/${mangaId}`, { method: 'DELETE' });

export const postProgress = (p: { source_id: string; manga_id: number; chapter_id: number; page: number; total: number }) =>
  clientFetch<{ ok: boolean; is_completed: boolean }>('/api/progress', {
    method: 'POST',
    body: JSON.stringify(p),
    keepalive: true,
  });
export const listContinueReading = (limit = 20) => clientFetch<Progress[]>(`/api/progress/continue?limit=${limit}`);

export const getSetting = async (key: string): Promise<string | null> => {
  const j = await clientFetch<{ key: string; value: string } | null>(`/api/settings/${key}`);
  return j?.value ?? null;
};
export const setSetting = (key: string, value: string) =>
  clientFetch<{ ok: boolean }>(`/api/settings/${key}`, { method: 'PUT', body: JSON.stringify({ value }) });

export const installExtension = (pkg: string) =>
  clientFetch(`/api/extensions/${encodeURIComponent(pkg)}/install`, { method: 'POST' });
export const uninstallExtension = (pkg: string) =>
  clientFetch(`/api/extensions/${encodeURIComponent(pkg)}/uninstall`, { method: 'POST' });

export const browseCatalog = (p: { q?: string; language?: string; nsfw?: boolean } = {}) => {
  const u = new URLSearchParams();
  if (p.q) u.set('q', p.q);
  if (p.language) u.set('language', p.language);
  u.set('nsfw', String(!!p.nsfw));
  return clientFetch<CatalogSource[]>(`/api/catalog/browse?${u}`);
};
export const syncCatalog = () => clientFetch<{ synced: number }>('/api/catalog/sync', { method: 'POST' });

export type InviteSummary = {
  id: number;
  code_prefix: string;
  max_uses: number;
  uses_count: number;
  expires_at: string | null;
  revoked_at: string | null;
  created_at: string;
};

export type CreatedInvite = InviteSummary & { code: string };

export const listInvites = () => clientFetch<InviteSummary[]>('/api/auth/invites');
export const createInvite = (p: { max_uses: number; expires_in_hours: number | null }) =>
  clientFetch<CreatedInvite>('/api/auth/invites', { method: 'POST', body: JSON.stringify(p) });
export const revokeInvite = (id: number) =>
  clientFetch<{ ok: boolean }>(`/api/auth/invites/${id}`, { method: 'DELETE' });

// Keep the old name for WebtoonViewer compatibility
export const postProgressClient = postProgress;
