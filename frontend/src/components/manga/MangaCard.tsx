import Link from 'next/link';
import type { Manga } from '@/lib/types';
export function MangaCard({ sourceId, manga }: { sourceId: string; manga: Manga }) {
  return (
    <Link href={`/sources/${encodeURIComponent(sourceId)}/manga/${manga.id}`}
          className="block border border-zinc-800 rounded overflow-hidden hover:border-zinc-600">
      {manga.thumbnailUrl
        ? // eslint-disable-next-line @next/next/no-img-element
          <img src={manga.thumbnailUrl} alt="" className="w-full aspect-[2/3] object-cover" />
        : <div className="w-full aspect-[2/3] bg-zinc-800" />}
      <div className="p-2 text-sm truncate">{manga.title}</div>
    </Link>
  );
}
