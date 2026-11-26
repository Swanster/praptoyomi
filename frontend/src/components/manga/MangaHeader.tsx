'use client';
import { useState } from 'react';
import type { Manga } from '@/lib/types';
import { addToLibrary, removeFromLibrary } from '@/lib/api.client';

export function MangaHeader({ manga }: { manga: Manga }) {
  const [inLibrary, setInLibrary] = useState(manga.inLibrary);
  const [busy, setBusy] = useState(false);

  async function toggle() {
    setBusy(true);
    try {
      if (inLibrary) await removeFromLibrary(manga.sourceId, manga.id);
      else await addToLibrary(manga.sourceId, manga.id);
      setInLibrary(!inLibrary);
    } catch {
      // keep current state; the button stays as-is on failure
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex gap-4">
      {manga.thumbnailUrl
        ? // eslint-disable-next-line @next/next/no-img-element
          <img src={manga.thumbnailUrl} alt="" className="w-40 aspect-[2/3] object-cover rounded" />
        : <div className="w-40 aspect-[2/3] bg-zinc-800 rounded" />}
      <div className="min-w-0 flex-1">
        <h1 className="text-xl font-semibold">{manga.title}</h1>
        {manga.author && <p className="text-sm text-zinc-500">{manga.author}</p>}
        {manga.description && <p className="text-sm mt-2 whitespace-pre-line">{manga.description}</p>}
        <button onClick={toggle} disabled={busy} className="mt-3 px-3 py-1 rounded bg-zinc-800 text-sm disabled:opacity-50">
          {inLibrary ? 'Remove from Library' : 'Add to Library'}
        </button>
      </div>
    </div>
  );
}
