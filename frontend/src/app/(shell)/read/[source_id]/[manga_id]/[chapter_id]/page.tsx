'use client';
import { useEffect, useState } from 'react';
import { getChapterPages } from '@/lib/api.client';
import { WebtoonViewer } from '@/components/reader/WebtoonViewer';
import type { ChapterPages } from '@/lib/types';

export default function ReadPage({ params }: { params: { source_id: string; manga_id: string; chapter_id: string } }) {
  const [data, setData] = useState<ChapterPages | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    setFailed(false);
    setData(null);
    (async () => {
      try {
        const d = await getChapterPages(Number(params.chapter_id));
        if (!cancelled) setData(d);
      } catch {
        if (!cancelled) setFailed(true);
      }
    })();
    return () => { cancelled = true; };
  }, [params.chapter_id]);
  if (failed) {
    return (
      <div className="mx-auto p-6 text-zinc-500" style={{ maxWidth: 'var(--reader-max-width)' }}>
        Failed to load chapter pages.
      </div>
    );
  }
  if (!data) return <div className="mx-auto" style={{ maxWidth: 'var(--reader-max-width)' }}>Loading…</div>;
  return (
    <div className="mx-auto" style={{ maxWidth: 'var(--reader-max-width)' }}>
      <WebtoonViewer
        sourceId={decodeURIComponent(params.source_id)}
        mangaId={Number(params.manga_id)}
        chapterId={Number(params.chapter_id)}
        pages={data.pages}
        pageCount={data.pageCount}
      />
    </div>
  );
}
