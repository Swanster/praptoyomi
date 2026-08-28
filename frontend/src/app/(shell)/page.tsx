import Link from 'next/link';
import { listContinueReading } from '@/lib/api';
import { Compass } from 'lucide-react';

export default async function Home() {
  let items: Awaited<ReturnType<typeof listContinueReading>> = [];
  try { items = await listContinueReading(20); } catch { items = []; }
  return (
    <div className="p-6 space-y-6">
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
