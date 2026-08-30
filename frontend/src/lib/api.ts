import 'server-only';
import { headers } from 'next/headers';
import type {
  Source, Manga, Chapter, ChapterPages, LibraryEntry, Progress, CatalogSource,
} from './types';

async function http<T>(path: string, init?: RequestInit): Promise<T> {
  // Server Components run with no `window`; `fetch` there requires an
  // absolute URL. Build it from the inbound request's Host header. The
  // `/api/:path*` rewrite in next.config.mjs then forwards the request
  // to the FastAPI backend.
  const h = await headers();
  const host = h.get('x-forwarded-host') ?? h.get('host') ?? 'localhost:3000';
  const proto = h.get('x-forwarded-proto') ?? 'http';
  const url = `${proto}://${host}${path}`;
  const r = await fetch(url, {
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
  return http<SourcesResp>(`/api/sources${qs ? '?' + qs : ''}`);
};
export const getSource = (id: string) => http<{ source: Source }>(`/api/sources/${encodeURIComponent(id)}`);

type MangaListResp = { fetchSourceManga: { mangas: Manga[]; hasNextPage: boolean } };
export const popular = (id: string, page = 1) => http<MangaListResp>(`/api/sources/${encodeURIComponent(id)}/popular?page=${page}`);
export const latest = (id: string, page = 1) => http<MangaListResp>(`/api/sources/${encodeURIComponent(id)}/latest?page=${page}`);
export const search = (id: string, q: string, page = 1) => {
  const u = new URLSearchParams({ q, page: String(page) });
  return http<MangaListResp>(`/api/sources/${encodeURIComponent(id)}/search?${u}`);
};

type MangaDetailResp = { fetchMangaAndChapters: { manga: Manga; chapters: Chapter[] } };
export const getManga = (id: number) => http<MangaDetailResp>(`/api/manga/${id}`);
export const getChapterPages = (id: number) => http<ChapterPages>(`/api/chapter/${id}/pages`);

export const listLibrary = () => http<LibraryEntry[]>('/api/library');
export const addToLibrary = (sourceId: string, mangaId: number) =>
  http<{ ok: boolean }>(`/api/library/${encodeURIComponent(sourceId)}/${mangaId}`, { method: 'POST' });
export const removeFromLibrary = (sourceId: string, mangaId: number) =>
  http<{ ok: boolean }>(`/api/library/${encodeURIComponent(sourceId)}/${mangaId}`, { method: 'DELETE' });

export const postProgress = (p: { source_id: string; manga_id: number; chapter_id: number; page: number; total: number }) =>
  http<{ ok: boolean; is_completed: boolean }>('/api/progress', { method: 'POST', body: JSON.stringify(p) });
export const listContinueReading = (limit = 20) => http<Progress[]>(`/api/progress/continue?limit=${limit}`);

export const getSetting = async (key: string): Promise<string | null> => {
  const j = await http<{ key: string; value: string } | null>(`/api/settings/${key}`);
  return j?.value ?? null;
};
export const setSetting = (key: string, value: string) =>
  http<{ ok: boolean }>(`/api/settings/${key}`, { method: 'PUT', body: JSON.stringify({ value }) });

export const installExtension = (pkg: string) =>
  http(`/api/extensions/${encodeURIComponent(pkg)}/install`, { method: 'POST' });
export const uninstallExtension = (pkg: string) =>
  http(`/api/extensions/${encodeURIComponent(pkg)}/uninstall`, { method: 'POST' });

export const browseCatalog = (p: { q?: string; language?: string; nsfw?: boolean } = {}) => {
  const u = new URLSearchParams();
  if (p.q) u.set('q', p.q);
  if (p.language) u.set('language', p.language);
  u.set('nsfw', String(!!p.nsfw));
  return http<CatalogSource[]>(`/api/catalog/browse?${u}`);
};
export const syncCatalog = () => http<{ synced: number }>('/api/catalog/sync', { method: 'POST' });

export const register = (username: string, password: string) =>
  http<{ ok: boolean; username: string }>('/api/auth/register', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });

export const login = (username: string, password: string) =>
  http<{ ok: boolean; username: string }>('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  });

export const logout = () =>
  http<{ ok: boolean }>('/api/auth/logout', { method: 'POST' });

export const getMe = () =>
  http<{ id: number; username: string; created_at: string }>('/api/auth/me');
