'use client';
import { useEffect, useRef, useState } from 'react';
import { ImageItem } from './ImageItem';
import { PageCounter } from './PageCounter';
import { postProgressClient } from '@/lib/api.client';

type Props = {
  sourceId: string;
  mangaId: number;
  chapterId: number;
  pages: string[];
  pageCount: number;
};

export function WebtoonViewer({ sourceId, mangaId, chapterId, pages, pageCount }: Props) {
  const [current, setCurrent] = useState(0);
  const total = pages.length;
  const lastSentRef = useRef(0);
  const refs = useRef<Array<HTMLDivElement | null>>([]);
  const setRef = (i: number) => (el: HTMLDivElement | null) => { refs.current[i] = el; };

  useEffect(() => {
    const obs = new IntersectionObserver(
      (entries) => {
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
        source_id: sourceId, manga_id: mangaId, chapter_id: chapterId,
        page: current, total: pageCount,
      }).catch(() => {});
    }, 5000);
    return () => clearTimeout(t);
  }, [current, sourceId, mangaId, chapterId, pageCount]);

  // Save on tab hide.
  useEffect(() => {
    const handler = () => {
      if (document.visibilityState === 'hidden' && current > 0) {
        postProgressClient({
          source_id: sourceId, manga_id: mangaId, chapter_id: chapterId,
          page: current, total: pageCount,
        }).catch(() => {});
      }
    };
    document.addEventListener('visibilitychange', handler);
    return () => document.removeEventListener('visibilitychange', handler);
  }, [current, sourceId, mangaId, chapterId, pageCount]);

  return (
    <div className="flex flex-col items-center">
      {pages.map((p, i) => (
        <div key={p} data-index={i} ref={setRef(i)}>
          <ImageItem url={p} alt={`page ${i + 1}`} />
        </div>
      ))}
      <PageCounter current={current} total={total} />
    </div>
  );
}
