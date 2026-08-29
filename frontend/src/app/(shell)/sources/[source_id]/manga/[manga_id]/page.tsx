import { getManga } from '@/lib/api';
export const runtime = 'edge';
import { MangaHeader } from '@/components/manga/MangaHeader';
import { ChapterList } from '@/components/manga/ChapterList';
import { notFound } from 'next/navigation';

export default async function MangaPage({ params }: { params: { source_id: string; manga_id: string } }) {
  const mid = Number(params.manga_id);
  let data;
  try { data = await getManga(mid); } catch { notFound(); }
  const { manga, chapters } = data.fetchMangaAndChapters;
  const canonical = manga.sourceId || decodeURIComponent(params.source_id);
  return (
    <div className="p-6 space-y-6">
      <MangaHeader manga={manga} />
      <section>
        <h2 className="text-lg font-semibold mb-2">Chapters</h2>
        <ChapterList sourceId={canonical} mangaId={manga.id} chapters={chapters} />
      </section>
    </div>
  );
}
