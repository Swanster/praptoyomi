export type Source = {
  id: string; packageName?: string; displayName: string; name: string;
  lang?: string; iconUrl: string | null; homeUrl: string | null; isNsfw: boolean;
  contentWarning?: string;
  extension?: { pkgName: string; name?: string; versionName?: string; isInstalled?: boolean } | null;
};
export type Manga = {
  id: number; title: string; thumbnailUrl: string | null; sourceId: string;
  description?: string | null; author?: string | null; artist?: string | null;
  status?: string | null; genre?: string[]; inLibrary: boolean;
};
export type Chapter = {
  id: number; name: string; chapterNumber: number; uploadDate: string | null;
  pageCount: number; isRead: boolean; lastPageRead: number; scanlator: string | null;
  url: string; sourceOrder: number;
};
export type ChapterPages = {
  chapter_id: number; manga_id: number | null; page_count: number;
  pages: string[];   // app-owned /api/chapter/{id}/page/{i}
};
export type LibraryEntry = { source_id: string; manga_id: number; added_at: string; title?: string | null; thumbnailUrl?: string | null };
export type Progress = {
  source_id: string; manga_id: number; chapter_id: number;
  last_page: number; page_count: number; is_completed: number; updated_at: string;
  title?: string | null; thumbnailUrl?: string | null;
  chapter_name?: string | null; chapter_number?: number | null;
};
export type CatalogSource = {
  id: string; package_name: string; name: string; language: string; content_warning: string;
};
