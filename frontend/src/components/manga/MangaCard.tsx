import Link from 'next/link';
import type { Manga } from '@/lib/types';

export function MangaCard({ sourceId, manga }: { sourceId: string; manga: Manga }) {
  return (
    <Link
      href={`/sources/${encodeURIComponent(sourceId)}/manga/${manga.id}`}
      className="group block rounded-lg border border-line bg-surface overflow-hidden hover:border-muted/60 transition-colors"
    >
      <div className="w-full aspect-[2/3] bg-elevated overflow-hidden">
        {manga.thumbnailUrl ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={manga.thumbnailUrl}
            alt={manga.title}
            loading="lazy"
            className="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-300"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-xs text-muted font-mono">
            No cover
          </div>
        )}
      </div>
      <div className="p-2.5">
        <div className="text-sm font-medium leading-snug line-clamp-2">{manga.title}</div>
      </div>
    </Link>
  );
}
