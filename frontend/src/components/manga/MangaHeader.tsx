'use client';
import { useState } from 'react';
import Link from 'next/link';
import { Bookmark, BookOpen, Check } from 'lucide-react';
import type { Manga } from '@/lib/types';
import { addToLibrary, removeFromLibrary } from '@/lib/api.client';
import { Button } from '@/components/ui/button';

export function MangaHeader({
  manga,
  continueHref,
  continueLabel,
}: {
  manga: Manga;
  continueHref?: string | null;
  continueLabel?: string;
}) {
  const [inLibrary, setInLibrary] = useState(manga.inLibrary);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function toggle() {
    setBusy(true);
    setError('');
    try {
      if (inLibrary) await removeFromLibrary(manga.sourceId, manga.id);
      else await addToLibrary(manga.sourceId, manga.id);
      setInLibrary(!inLibrary);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update library');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative overflow-hidden rounded-2xl border border-line bg-surface">
      {manga.thumbnailUrl && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={manga.thumbnailUrl}
          alt=""
          aria-hidden="true"
          className="absolute inset-0 w-full h-full object-cover opacity-15 blur-2xl scale-110 pointer-events-none"
        />
      )}
      <div className="relative p-4 sm:p-6 flex flex-col sm:flex-row gap-5">
        <div className="w-32 sm:w-40 mx-auto sm:mx-0 aspect-[2/3] rounded-xl overflow-hidden bg-elevated border border-line shrink-0 shadow-sm">
          {manga.thumbnailUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={manga.thumbnailUrl} alt={manga.title} className="w-full h-full object-cover" />
          ) : (
            <div className="w-full h-full flex items-center justify-center text-xs font-mono text-muted">
              No cover
            </div>
          )}
        </div>

        <div className="min-w-0 flex-1 flex flex-col justify-between gap-4">
          <div className="space-y-2.5 text-center sm:text-left">
            <h1 className="text-xl sm:text-2xl font-bold tracking-tight leading-snug">
              {manga.title}
            </h1>

            <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2 text-xs text-muted">
              {manga.author && <span>By {manga.author}</span>}
              {manga.artist && manga.artist !== manga.author && <span>• Art: {manga.artist}</span>}
              {manga.status && (
                <span className="px-2 py-0.5 rounded-md border border-line bg-elevated/70 font-mono text-[11px] uppercase">
                  {manga.status}
                </span>
              )}
            </div>

            {manga.genre && manga.genre.length > 0 && (
              <div className="flex flex-wrap justify-center sm:justify-start gap-1.5 pt-0.5">
                {manga.genre.slice(0, 8).map((g) => (
                  <span
                    key={g}
                    className="px-2 py-0.5 rounded-md border border-line bg-bg/70 text-[11px] text-muted"
                  >
                    {g}
                  </span>
                ))}
              </div>
            )}

            {manga.description && (
              <p className="text-sm text-muted leading-relaxed line-clamp-4 sm:line-clamp-none whitespace-pre-line pt-1 text-left">
                {manga.description}
              </p>
            )}
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap justify-center sm:justify-start gap-2.5">
              {continueHref && (
                <Link
                  href={continueHref}
                  className="inline-flex items-center justify-center gap-2 h-10 px-5 rounded-lg bg-accent text-accent-fg text-sm font-medium hover:opacity-90 transition-opacity"
                >
                  <BookOpen size={16} />
                  <span>{continueLabel || 'Start Reading'}</span>
                </Link>
              )}
              <Button variant="secondary" onClick={toggle} disabled={busy} className="gap-2">
                {inLibrary ? <Check size={16} /> : <Bookmark size={16} />}
                <span>{inLibrary ? 'In Library' : 'Add to Library'}</span>
              </Button>
            </div>
            {error && <p className="text-xs text-red-500">{error}</p>}
          </div>
        </div>
      </div>
    </div>
  );
}
