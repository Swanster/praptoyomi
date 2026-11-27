import Link from 'next/link';
import type { Chapter } from '@/lib/types';

function formatReleaseDate(uploadDate: string | null | undefined): string | null {
  if (!uploadDate) return null;
  const trimmed = uploadDate.trim();
  if (!trimmed || trimmed === '0') return null;

  let date: Date;
  if (/^\d+$/.test(trimmed)) {
    const n = Number(trimmed);
    if (!Number.isFinite(n) || n <= 0) return null;
    date = new Date(n < 1e11 ? n * 1000 : n);
  } else {
    date = new Date(trimmed);
  }
  if (Number.isNaN(date.getTime())) return null;
  return new Intl.DateTimeFormat('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(date);
}

export function ChapterList({ sourceId, mangaId, chapters }: { sourceId: string; mangaId: number; chapters: Chapter[] }) {
  if (chapters.length === 0) return <p className="text-zinc-500 text-sm">No chapters.</p>;
  return (
    <ul className="divide-y divide-zinc-800">
      {chapters.map((c) => {
        const releaseDate = formatReleaseDate(c.uploadDate);
        const pageInfo =
          !c.isRead && c.lastPageRead > 0 && c.pageCount > 0
            ? `p. ${c.lastPageRead}/${c.pageCount}`
            : `${c.pageCount} pg`;
        return (
          <li key={c.id}>
            <Link
              href={`/read/${encodeURIComponent(sourceId)}/${mangaId}/${c.id}`}
              className="flex justify-between items-center gap-3 py-2 hover:bg-zinc-900 px-2 rounded"
            >
              <span className={c.isRead ? 'truncate text-zinc-500' : 'truncate'}>
                {c.name || `Ch. ${c.chapterNumber}`}
              </span>
              <span className="text-xs text-zinc-500 ml-2 shrink-0 flex items-center gap-2">
                {c.isRead && <span aria-label="Read">✓</span>}
                {releaseDate && <span>{releaseDate}</span>}
                <span>{pageInfo}</span>
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
