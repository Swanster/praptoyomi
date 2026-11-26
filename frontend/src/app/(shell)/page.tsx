'use client';
import { useEffect, useState } from 'react';
import { listContinueReading, listLibrary } from '@/lib/api.client';
import { MangaCard } from '@/components/manga/MangaCard';
import { Compass } from 'lucide-react';
import Link from 'next/link';
import type { LibraryEntry, Progress } from '@/lib/types';

export default function Home() {
  const [favs, setFavs] = useState<LibraryEntry[]>([]);
  const [items, setItems] = useState<Progress[]>([]);
  useEffect(() => {
    (async () => {
      try { setFavs(await listLibrary()); } catch { setFavs([]); }
      try { setItems(await listContinueReading(20)); } catch { setItems([]); }
    })();
  }, []);
  return (
    <div className="p-6 space-y-6">
      <section>
        <h2 className="text-lg font-semibold mb-3">Favorites</h2>
        {favs.length === 0 ? (
          <div className="text-zinc-500 text-sm">
            No favorites yet. Add some from a <Link className="underline" href="/sources">manga page</Link>.
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3">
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
                } as { id: number; title: string; thumbnailUrl: string | null; sourceId: string; inLibrary: boolean }}
              />
            ))}
          </div>
        )}
      </section>
      <section>
        <h2 className="text-lg font-semibold mb-3">Continue Reading</h2>
        {items.length === 0 ? (
          <div className="text-zinc-500 text-sm">
            Nothing yet. Go to <Link className="underline" href="/sources">Sources</Link>.
          </div>
        ) : (
          <ul className="space-y-1 text-sm">
            {items.map((it) => (
              <li key={`${it.source_id}-${it.manga_id}`}>
                <Link className="underline" href={`/read/${encodeURIComponent(it.source_id)}/${it.manga_id}/${it.chapter_id}`}>
                  Resume chapter {it.chapter_id} (page {it.last_page}/{it.page_count})
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section><Link href="/sources" className="inline-flex items-center gap-1 underline"><Compass size={16} /> Browse sources</Link></section>
    </div>
  );
}
