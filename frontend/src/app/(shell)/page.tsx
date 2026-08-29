import Link from 'next/link';
export const runtime = 'edge';
import { listContinueReading, listLibrary } from '@/lib/api';
import { MangaCard } from '@/components/manga/MangaCard';
import { Compass } from 'lucide-react';
import type { Manga } from '@/lib/types';

export default async function Home() {
  let favs: Awaited<ReturnType<typeof listLibrary>> = [];
  let items: Awaited<ReturnType<typeof listContinueReading>> = [];
  try { favs = await listLibrary(); } catch { favs = []; }
  try { items = await listContinueReading(20); } catch { items = []; }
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
                } as Manga}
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
