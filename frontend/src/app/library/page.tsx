import Link from 'next/link';
import { listLibrary } from '@/lib/api';

export default async function LibraryPage() {
  let items: Awaited<ReturnType<typeof listLibrary>> = [];
  try { items = await listLibrary(); } catch { items = []; }
  return (
    <div className="p-6">
      <h2 className="text-lg font-semibold mb-3">Library</h2>
      {items.length === 0 ? (
        <p className="text-zinc-500 text-sm">No favorites yet. Add some from a manga page.</p>
      ) : (
        <ul className="space-y-1 text-sm">
          {items.map((it) => (
            <li key={`${it.source_id}-${it.manga_id}`}>
              <Link className="underline" href={`/sources/${encodeURIComponent(it.source_id)}/manga/${it.manga_id}`}>
                Manga {it.manga_id} in {it.source_id}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
