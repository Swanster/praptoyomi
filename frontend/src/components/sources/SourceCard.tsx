import Link from 'next/link';
import type { Source } from '@/lib/types';

export function SourceCard({ source }: { source: Source }) {
  return (
    <Link
      href={`/sources/${encodeURIComponent(source.id)}`}
      className="flex items-center gap-3 p-3.5 rounded-xl border border-line bg-surface hover:border-muted/60 transition-colors min-h-[64px]"
    >
      {source.iconUrl ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={source.iconUrl} alt="" width={36} height={36} className="w-9 h-9 rounded-lg object-cover shrink-0 bg-elevated" />
      ) : (
        <div className="w-9 h-9 rounded-lg bg-elevated border border-line shrink-0 flex items-center justify-center text-xs font-mono text-muted">
          {(source.lang || '?').toUpperCase()}
        </div>
      )}
      <div className="min-w-0 flex-1">
        <div className="font-medium text-sm truncate">{source.displayName || source.name}</div>
        <div className="mt-0.5 flex items-center gap-1.5 text-[11px] font-mono text-muted">
          <span className="uppercase">{source.lang}</span>
          {source.isNsfw && (
            <span className="px-1.5 py-0.2 rounded border border-accent/40 text-accent">
              NSFW
            </span>
          )}
        </div>
      </div>
    </Link>
  );
}
