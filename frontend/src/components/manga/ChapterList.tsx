'use client';
import { useMemo, useState } from 'react';
import Link from 'next/link';
import { ArrowUpDown } from 'lucide-react';
import type { Chapter } from '@/lib/types';
import { cn } from '@/lib/utils';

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

export function ChapterList({
  sourceId,
  mangaId,
  chapters,
}: {
  sourceId: string;
  mangaId: number;
  chapters: Chapter[];
}) {
  const [sort, setSort] = useState<'newest' | 'oldest'>('newest');
  const [unreadOnly, setUnreadOnly] = useState(false);

  const visible = useMemo(() => {
    const filtered = unreadOnly ? chapters.filter((c) => !c.isRead) : chapters;
    return [...filtered].sort((a, b) => {
      const diff = (b.chapterNumber ?? 0) - (a.chapterNumber ?? 0);
      if (diff !== 0) return sort === 'newest' ? diff : -diff;
      return sort === 'newest' ? a.sourceOrder - b.sourceOrder : b.sourceOrder - a.sourceOrder;
    });
  }, [chapters, sort, unreadOnly]);

  if (chapters.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-line bg-surface/50 p-6 text-sm text-muted">
        No chapters available.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-mono uppercase tracking-wider text-muted">
          {visible.length} of {chapters.length} chapters
        </span>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setUnreadOnly((v) => !v)}
            className={cn(
              'h-8 px-3 rounded-lg border text-xs font-medium transition-colors',
              unreadOnly
                ? 'border-accent/50 bg-accent/10 text-accent'
                : 'border-line bg-surface text-muted hover:text-fg'
            )}
          >
            Unread only
          </button>
          <button
            type="button"
            onClick={() => setSort((s) => (s === 'newest' ? 'oldest' : 'newest'))}
            className="h-8 px-3 rounded-lg border border-line bg-surface text-xs font-medium text-fg hover:border-muted/60 inline-flex items-center gap-1.5 transition-colors"
          >
            <ArrowUpDown size={13} />
            <span>{sort === 'newest' ? 'Newest' : 'Oldest'}</span>
          </button>
        </div>
      </div>

      {visible.length === 0 ? (
        <div className="rounded-xl border border-dashed border-line bg-surface/50 p-6 text-sm text-muted">
          All chapters read.
        </div>
      ) : (
        <ul className="divide-y divide-line rounded-xl border border-line bg-surface overflow-hidden">
          {visible.map((c) => {
            const releaseDate = formatReleaseDate(c.uploadDate);
            const pageInfo =
              !c.isRead && c.lastPageRead > 0 && c.pageCount > 0
                ? `p. ${c.lastPageRead}/${c.pageCount}`
                : `${c.pageCount} pg`;
            return (
              <li key={c.id}>
                <Link
                  href={`/read/${encodeURIComponent(sourceId)}/${mangaId}/${c.id}`}
                  className="flex justify-between items-center gap-3 min-h-[48px] py-2.5 px-3.5 hover:bg-elevated/70 transition-colors"
                >
                  <span className="flex items-center gap-2.5 min-w-0">
                    <span
                      aria-hidden="true"
                      className={cn(
                        'w-2 h-2 rounded-full shrink-0',
                        c.isRead ? 'bg-transparent' : 'bg-accent'
                      )}
                    />
                    <span className={cn('truncate text-sm', c.isRead ? 'text-muted' : 'text-fg font-medium')}>
                      {c.name || `Ch. ${c.chapterNumber}`}
                    </span>
                  </span>
                  <span className="text-xs font-mono tabular-nums text-muted ml-2 shrink-0 flex items-center gap-2">
                    {c.isRead && <span aria-label="Read">✓</span>}
                    {releaseDate && <span>{releaseDate}</span>}
                    <span>{pageInfo}</span>
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
