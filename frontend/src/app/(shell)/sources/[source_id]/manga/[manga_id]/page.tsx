'use client';
import { useEffect, useState } from 'react';
import { getManga } from '@/lib/api.client';
import { MangaHeader } from '@/components/manga/MangaHeader';
import { ChapterList } from '@/components/manga/ChapterList';

export default function MangaPage({ params }: { params: { source_id: string; manga_id: string } }) {
  const [data, setData] = useState<any>(null);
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
  if (missing) return <div className="p-6 text-zinc-500">Manga not found.</div>;
  if (!data) return <div className="p-6">Loading…</div>;
  const { manga, chapters } = data.fetchMangaAndChapters;
  const canonical = manga.sourceId || decodeURIComponent(params.source_id);
  return (
    <div className="p-6 space-y-6">
      <MangaHeader key={manga.id} manga={manga} />
      <section>
        <h2 className="text-lg font-semibold mb-2">Chapters</h2>
        <ChapterList sourceId={canonical} mangaId={manga.id} chapters={chapters} />
      </section>
    </div>
  );
}
