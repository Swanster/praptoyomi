'use client';
import { useEffect, useMemo, useState } from 'react';
import { getManga } from '@/lib/api.client';
import { MangaHeader } from '@/components/manga/MangaHeader';
import { ChapterList } from '@/components/manga/ChapterList';
import type { Chapter, Manga } from '@/lib/types';

type MangaPayload = {
  fetchMangaAndChapters: { manga: Manga; chapters: Chapter[] };
};

export default function MangaPage({ params }: { params: { source_id: string; manga_id: string } }) {
  const [data, setData] = useState<MangaPayload | null>(null);
  const [missing, setMissing] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setMissing(false);
    setData(null);
    (async () => {
      try {
        const d = await getManga(Number(params.manga_id));
        if (!cancelled) setData(d);
      } catch {
        if (!cancelled) setMissing(true);
      }
    })();
    return () => { cancelled = true; };
  }, [params.manga_id]);

  const continueTarget = useMemo(() => {
    if (!data) return null;
    const chapters = data.fetchMangaAndChapters.chapters;
    if (chapters.length === 0) return null;
    const readingOrder = [...chapters].sort((a, b) => {
      const diff = (a.chapterNumber ?? 0) - (b.chapterNumber ?? 0);
      return diff !== 0 ? diff : b.sourceOrder - a.sourceOrder;
    });
    const inProgress = [...readingOrder].reverse().find((c) => !c.isRead && c.lastPageRead > 0);
    const nextUnread = readingOrder.find((c) => !c.isRead);
    const ch = inProgress ?? nextUnread ?? readingOrder[0];
    const started = readingOrder.some((c) => c.isRead || c.lastPageRead > 0);
    const chText = ch.name || `Ch. ${ch.chapterNumber}`;
    return {
      chapter: ch,
      label: started ? `Continue · ${chText}` : `Start Reading · ${chText}`,
    };
  }, [data]);

  if (missing) {
    return (
      <div className="max-w-4xl mx-auto p-4 md:p-6">
        <div className="rounded-xl border border-line bg-surface p-6 text-sm text-muted">
          Manga not found.
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="max-w-4xl mx-auto p-4 md:p-6 space-y-6">
        <div className="h-56 rounded-2xl border border-line bg-surface animate-pulse" />
        <div className="space-y-2">
          {[0, 1, 2, 3, 4].map((i) => (
            <div key={i} className="h-12 rounded-xl border border-line bg-surface animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  const { manga, chapters } = data.fetchMangaAndChapters;
  const canonical = manga.sourceId || decodeURIComponent(params.source_id);
  const continueHref = continueTarget
    ? `/read/${encodeURIComponent(canonical)}/${manga.id}/${continueTarget.chapter.id}`
    : null;

  return (
    <div className="max-w-4xl mx-auto p-4 md:p-6 space-y-6">
      <MangaHeader
        key={manga.id}
        manga={manga}
        continueHref={continueHref}
        continueLabel={continueTarget?.label}
      />
      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Chapters</h2>
        <ChapterList sourceId={canonical} mangaId={manga.id} chapters={chapters} />
      </section>
    </div>
  );
}
