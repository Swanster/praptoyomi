'use client';
import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { getChapterPages, getManga } from '@/lib/api.client';
import { WebtoonViewer } from '@/components/reader/WebtoonViewer';
import type { Chapter, ChapterPages, Manga } from '@/lib/types';

type MangaMeta = { manga: Manga; chapters: Chapter[] } | null;

export default function ReadPage({
  params,
}: {
  params: { source_id: string; manga_id: string; chapter_id: string };
}) {
  const sourceId = decodeURIComponent(params.source_id);
  const mangaId = Number(params.manga_id);
  const chapterId = Number(params.chapter_id);

  const [data, setData] = useState<ChapterPages | null>(null);
  const [mangaMeta, setMangaMeta] = useState<MangaMeta>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    setData(null);
    (async () => {
      const [pagesRes, mangaRes] = await Promise.allSettled([
        getChapterPages(chapterId),
        getManga(mangaId),
      ]);
      if (cancelled) return;
      if (pagesRes.status === 'fulfilled') {
        setData(pagesRes.value);
      } else {
        setFailed(true);
      }
      if (mangaRes.status === 'fulfilled') {
        setMangaMeta(mangaRes.value.fetchMangaAndChapters);
      }
    })();
    return () => { cancelled = true; };
  }, [chapterId, mangaId]);

  const navInfo = useMemo(() => {
    if (!mangaMeta) return null;
    const ordered = [...mangaMeta.chapters].sort((a, b) => {
      const diff = (a.chapterNumber ?? 0) - (b.chapterNumber ?? 0);
      return diff !== 0 ? diff : b.sourceOrder - a.sourceOrder;
    });
    const idx = ordered.findIndex((c) => c.id === chapterId);
    const cur = idx >= 0 ? ordered[idx] : undefined;
    const prev = idx > 0 ? ordered[idx - 1] : undefined;
    const next = idx >= 0 && idx + 1 < ordered.length ? ordered[idx + 1] : undefined;
    const base = `/read/${encodeURIComponent(sourceId)}/${mangaId}`;
    return {
      mangaTitle: mangaMeta.manga.title,
      chapterLabel: cur ? cur.name || `Ch. ${cur.chapterNumber}` : undefined,
      initialPage: cur && !cur.isRead ? cur.lastPageRead : 0,
      prevHref: prev ? `${base}/${prev.id}` : null,
      nextHref: next ? `${base}/${next.id}` : null,
    };
  }, [mangaMeta, chapterId, sourceId, mangaId]);

  if (failed) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center gap-3 p-6 text-sm text-muted">
        <p>Failed to load chapter pages.</p>
        <Link
          href={`/sources/${encodeURIComponent(sourceId)}/manga/${mangaId}`}
          className="px-4 py-2 rounded-lg border border-line bg-surface text-fg hover:border-muted/60"
        >
          Back to Manga
        </Link>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="min-h-screen flex items-center justify-center text-xs font-mono text-muted">
        Loading chapter…
      </div>
    );
  }

  return (
    <WebtoonViewer
      sourceId={sourceId}
      mangaId={mangaId}
      chapterId={chapterId}
      mangaTitle={navInfo?.mangaTitle}
      chapterLabel={navInfo?.chapterLabel}
      initialPage={navInfo?.initialPage}
      prevChapterHref={navInfo?.prevHref}
      nextChapterHref={navInfo?.nextHref}
      pages={data.pages}
      pageCount={data.page_count ?? data.pages.length}
    />
  );
}
