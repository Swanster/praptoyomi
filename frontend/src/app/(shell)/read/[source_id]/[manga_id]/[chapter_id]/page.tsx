import { getChapterPages } from '@/lib/api';
export const runtime = 'edge';
import { WebtoonViewer } from '@/components/reader/WebtoonViewer';

export default async function ReadPage({ params }: { params: { source_id: string; manga_id: string; chapter_id: string } }) {
  const sourceId = decodeURIComponent(params.source_id);
  const mangaId = Number(params.manga_id);
  const chapterId = Number(params.chapter_id);
  const data = await getChapterPages(chapterId);
  return (
    <div className="mx-auto" style={{ maxWidth: 'var(--reader-max-width)' }}>
      <WebtoonViewer
        sourceId={sourceId}
        mangaId={mangaId}
        chapterId={chapterId}
        pages={data.pages}
        pageCount={data.pageCount}
      />
    </div>
  );
}
