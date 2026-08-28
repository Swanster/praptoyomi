import type { Manga } from '@/lib/types';
import { addToLibrary, removeFromLibrary } from '@/lib/api';
import { revalidatePath } from 'next/cache';

export function MangaHeader({ manga }: { manga: Manga }) {
  async function toggle() {
    'use server';
    if (manga.inLibrary) await removeFromLibrary(manga.sourceId, manga.id);
    else await addToLibrary(manga.sourceId, manga.id);
    revalidatePath(`/sources/${encodeURIComponent(manga.sourceId)}/manga/${manga.id}`);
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
        <form action={toggle} className="mt-3">
          <button className="px-3 py-1 rounded bg-zinc-800 text-sm">
            {manga.inLibrary ? 'Remove from Library' : 'Add to Library'}
          </button>
        </form>
      </div>
    </div>
  );
}
