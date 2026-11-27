'use client';
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft, ChevronLeft, ChevronRight } from 'lucide-react';
import { ImageItem } from './ImageItem';
import { PageCounter } from './PageCounter';
import { postProgressClient } from '@/lib/api.client';

type Props = {
  sourceId: string;
  mangaId: number;
  chapterId: number;
  mangaTitle?: string;
  chapterLabel?: string;
  initialPage?: number;
  prevChapterHref?: string | null;
  nextChapterHref?: string | null;
  pages: string[];
  pageCount: number;
};

export function WebtoonViewer({
  sourceId,
  mangaId,
  chapterId,
  mangaTitle,
  chapterLabel,
  initialPage = 0,
  prevChapterHref = null,
  nextChapterHref = null,
  pages,
  pageCount,
}: Props) {
  const total = pages.length;
  const clampedInitial = initialPage > 1 && initialPage <= total ? initialPage : 0;
  const [current, setCurrent] = useState(clampedInitial || 1);
  const [controlsOpen, setControlsOpen] = useState(true);
  const lastSentRef = useRef(clampedInitial);
  const restoringRef = useRef(clampedInitial > 1);
  const refs = useRef<Array<HTMLDivElement | null>>([]);
  const setRef = (i: number) => (el: HTMLDivElement | null) => {
    refs.current[i] = el;
  };

  // Restore scroll position when opening an in-progress chapter.
  useEffect(() => {
    if (clampedInitial <= 1) {
      restoringRef.current = false;
      return;
    }
    restoringRef.current = true;
    const el = refs.current[clampedInitial - 1];
    if (el) {
      el.scrollIntoView({ behavior: 'auto', block: 'start' });
    }
    const timer = setTimeout(() => {
      restoringRef.current = false;
    }, 350);
    return () => clearTimeout(timer);
  }, [chapterId, clampedInitial]);

  useEffect(() => {
    const obs = new IntersectionObserver(
      (entries) => {
        if (restoringRef.current) return;
        let best: { i: number; ratio: number } | null = null;
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          const i = Number((e.target as HTMLElement).dataset.index);
          if (!Number.isFinite(i)) continue;
          if (!best || e.intersectionRatio > best.ratio) best = { i, ratio: e.intersectionRatio };
        }
        if (best) setCurrent(best.i + 1);
      },
      { threshold: [0, 0.5, 1] }
    );
    refs.current.forEach((el) => el && obs.observe(el));
    return () => obs.disconnect();
  }, [pages]);

  // Debounced progress save.
  useEffect(() => {
    if (current <= 0) return;
    const t = setTimeout(() => {
      if (lastSentRef.current === current) return;
      lastSentRef.current = current;
      postProgressClient({
        source_id: sourceId,
        manga_id: mangaId,
        chapter_id: chapterId,
        page: current,
        total: pageCount,
      }).catch(() => {});
    }, 5000);
    return () => clearTimeout(t);
  }, [current, sourceId, mangaId, chapterId, pageCount]);

  // Save on tab hide.
  useEffect(() => {
    const handler = () => {
      if (document.visibilityState === 'hidden' && current > 0) {
        postProgressClient({
          source_id: sourceId,
          manga_id: mangaId,
          chapter_id: chapterId,
          page: current,
          total: pageCount,
        }).catch(() => {});
      }
    };
    document.addEventListener('visibilitychange', handler);
    return () => document.removeEventListener('visibilitychange', handler);
  }, [current, sourceId, mangaId, chapterId, pageCount]);

  const mangaHref = `/sources/${encodeURIComponent(sourceId)}/manga/${mangaId}`;
  const pct = total > 0 ? Math.min(100, Math.round((current / total) * 100)) : 0;

  return (
    <div className="min-h-screen bg-bg">
      {controlsOpen && (
        <header
          onClick={(e) => e.stopPropagation()}
          className="fixed top-0 inset-x-0 z-30 h-14 border-b border-line bg-bg/90 backdrop-blur px-3 sm:px-5 flex items-center gap-3"
        >
          <Link
            href={mangaHref}
            className="h-9 px-2.5 inline-flex items-center gap-1.5 rounded-lg text-sm text-muted hover:text-fg hover:bg-elevated transition-colors shrink-0"
          >
            <ArrowLeft size={16} />
            <span className="hidden sm:inline">Manga</span>
          </Link>
          <div className="min-w-0 flex-1">
            <div className="text-sm font-medium truncate">{mangaTitle || 'Reader'}</div>
            {chapterLabel && <div className="text-xs text-muted truncate">{chapterLabel}</div>}
          </div>
        </header>
      )}

      <div
        onClick={() => setControlsOpen((v) => !v)}
        className="mx-auto flex flex-col items-center cursor-pointer"
        style={{ maxWidth: 'var(--reader-max-width)' }}
      >
        {pages.map((p, i) => (
          <div key={p} data-index={i} ref={setRef(i)} className="w-full">
            <ImageItem
              url={p}
              alt={`page ${i + 1}`}
              eager={clampedInitial > 1 ? i < clampedInitial : i < 2}
            />
          </div>
        ))}
      </div>

      <footer
        onClick={(e) => e.stopPropagation()}
        className="mx-auto px-4 py-8 pb-24 flex flex-wrap items-center justify-center gap-3"
        style={{ maxWidth: 'var(--reader-max-width)' }}
      >
        {prevChapterHref && (
          <Link
            href={prevChapterHref}
            className="h-10 px-4 inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface text-sm font-medium hover:border-muted/60"
          >
            <ChevronLeft size={16} /> Previous
          </Link>
        )}
        <Link
          href={mangaHref}
          className="h-10 px-4 inline-flex items-center rounded-lg border border-line bg-surface text-sm font-medium hover:border-muted/60"
        >
          All Chapters
        </Link>
        {nextChapterHref && (
          <Link
            href={nextChapterHref}
            className="h-10 px-5 inline-flex items-center gap-1.5 rounded-lg bg-accent text-accent-fg text-sm font-medium hover:opacity-90"
          >
            Next Chapter <ChevronRight size={16} />
          </Link>
        )}
      </footer>

      {controlsOpen && (
        <div
          onClick={(e) => e.stopPropagation()}
          className="fixed bottom-0 inset-x-0 z-30 border-t border-line bg-bg/90 backdrop-blur px-4 py-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))]"
        >
          <div className="max-w-2xl mx-auto space-y-2">
            <div className="h-1 w-full rounded-full bg-elevated overflow-hidden">
              <div className="h-full bg-accent transition-[width]" style={{ width: `${pct}%` }} />
            </div>
            <div className="flex items-center justify-between gap-3">
              {prevChapterHref ? (
                <Link
                  href={prevChapterHref}
                  className="h-9 px-3 inline-flex items-center gap-1 rounded-lg border border-line bg-surface text-xs font-medium hover:border-muted/60"
                >
                  <ChevronLeft size={14} /> Prev
                </Link>
              ) : (
                <span className="h-9 px-3 inline-flex items-center rounded-lg border border-line/50 text-xs text-muted/50">
                  Prev
                </span>
              )}

              <PageCounter current={current} total={total} />

              {nextChapterHref ? (
                <Link
                  href={nextChapterHref}
                  className="h-9 px-3 inline-flex items-center gap-1 rounded-lg bg-accent text-accent-fg text-xs font-medium hover:opacity-90"
                >
                  Next <ChevronRight size={14} />
                </Link>
              ) : (
                <span className="h-9 px-3 inline-flex items-center rounded-lg border border-line/50 text-xs text-muted/50">
                  Next
                </span>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
