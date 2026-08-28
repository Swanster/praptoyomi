import Link from 'next/link';
import type { Chapter } from '@/lib/types';
export function ChapterList({ sourceId, mangaId, chapters }: { sourceId: string; mangaId: number; chapters: Chapter[] }) {
  if (chapters.length === 0) return <p className="text-zinc-500 text-sm">No chapters.</p>;
  return (
    <ul className="divide-y divide-zinc-800">
      {chapters.map((c) => (
        <li key={c.id}>
          <Link href={`/read/${encodeURIComponent(sourceId)}/${mangaId}/${c.id}`}
                className="flex justify-between items-center py-2 hover:bg-zinc-900 px-2 rounded">
            <span className="truncate">{c.name || `Ch. ${c.chapterNumber}`}</span>
            <span className="text-xs text-zinc-500 ml-2 shrink-0">{c.isRead ? '✓ ' : ''}{c.pageCount} pg</span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
