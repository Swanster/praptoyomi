'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Compass } from 'lucide-react';
import { listContinueReading, listLibrary } from '@/lib/api.client';
import { MangaCard } from '@/components/manga/MangaCard';
import type { LibraryEntry, Progress } from '@/lib/types';

function progressPercent(it: Progress): number {
  if (it.is_completed) return 100;
  if (!it.page_count || it.page_count <= 0) return 0;
  return Math.min(100, Math.max(4, Math.round((it.last_page / it.page_count) * 100)));
}

function chapterLabel(it: Progress): string {
  if (it.chapter_number != null && it.chapter_number >= 0) return `Ch. ${it.chapter_number}`;
  if (it.chapter_name) return it.chapter_name;
  return `Ch. #${it.chapter_id}`;
}

export default function Home() {
  const [favs, setFavs] = useState<LibraryEntry[]>([]);
  const [items, setItems] = useState<Progress[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      const [libRes, progRes] = await Promise.allSettled([
        listLibrary(),
        listContinueReading(20),
      ]);
      if (cancelled) return;
      setFavs(libRes.status === 'fulfilled' ? libRes.value : []);
      setItems(progRes.status === 'fulfilled' ? progRes.value : []);
      setLoading(false);
    })();
    return () => { cancelled = true; };
  }, []);

  return (
    <div className="max-w-6xl mx-auto p-4 md:p-6 space-y-8">
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-mono uppercase tracking-wider text-muted">Continue Reading</h2>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {[0, 1, 2].map((i) => (
              <div key={i} className="h-24 rounded-xl border border-line bg-surface animate-pulse" />
            ))}
          </div>
        ) : items.length === 0 ? (
          <div className="rounded-xl border border-dashed border-line bg-surface/50 p-5 text-sm text-muted">
            Nothing read yet. Pick a title from{' '}
            <Link className="text-fg font-medium underline underline-offset-4 hover:text-accent" href="/sources">
              Sources
            </Link>
            .
          </div>
        ) : (
          <div className="flex gap-3 overflow-x-auto pb-2 snap-x md:grid md:grid-cols-2 lg:grid-cols-3 md:overflow-visible md:pb-0">
            {items.map((it) => {
              const pct = progressPercent(it);
              return (
                <Link
                  key={`${it.source_id}-${it.manga_id}`}
                  href={`/read/${encodeURIComponent(it.source_id)}/${it.manga_id}/${it.chapter_id}`}
                  className="snap-start shrink-0 w-[260px] md:w-auto flex gap-3 p-3 rounded-xl border border-line bg-surface hover:border-muted/60 transition-colors"
                >
                  <div className="w-14 aspect-[2/3] rounded-md overflow-hidden bg-elevated shrink-0">
                    {it.thumbnailUrl ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={it.thumbnailUrl} alt={it.title ?? ''} className="w-full h-full object-cover" />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center text-[10px] font-mono text-muted">
                        #
                      </div>
                    )}
                  </div>
                  <div className="min-w-0 flex-1 flex flex-col justify-between py-0.5">
                    <div>
                      <div className="text-sm font-medium truncate">
                        {it.title || `Manga #${it.manga_id}`}
                      </div>
                      <div className="text-xs text-muted truncate mt-0.5">{chapterLabel(it)}</div>
                    </div>
                    <div className="space-y-1.5">
                      <div className="flex justify-between text-[11px] font-mono tabular-nums text-muted">
                        <span>{it.is_completed ? 'Completed' : `p. ${it.last_page}/${it.page_count}`}</span>
                        <span>{pct}%</span>
                      </div>
                      <div className="h-1 w-full rounded-full bg-elevated overflow-hidden">
                        <div className="h-full rounded-full bg-accent" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-xs font-mono uppercase tracking-wider text-muted">Favorites</h2>
          <Link
            href="/sources"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-muted hover:text-fg transition-colors"
          >
            <Compass size={14} /> Browse sources
          </Link>
        </div>

        {loading ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3.5">
            {[0, 1, 2, 3, 4, 5].map((i) => (
              <div key={i} className="aspect-[2/3] rounded-lg border border-line bg-surface animate-pulse" />
            ))}
          </div>
        ) : favs.length === 0 ? (
          <div className="rounded-xl border border-dashed border-line bg-surface/50 p-5 text-sm text-muted">
            No favorites yet. Open any manga from{' '}
            <Link className="text-fg font-medium underline underline-offset-4 hover:text-accent" href="/sources">
              Sources
            </Link>{' '}
            and tap Add to Library.
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3.5">
            {favs.map((f) => (
              <MangaCard
                key={`${f.source_id}-${f.manga_id}`}
                sourceId={f.source_id}
                manga={{
                  id: f.manga_id,
                  title: f.title ?? '',
                  thumbnailUrl: f.thumbnailUrl ?? null,
                  sourceId: f.source_id,
                  inLibrary: true,
                }}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
