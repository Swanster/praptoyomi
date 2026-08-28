import Link from 'next/link';
import type { Source } from '@/lib/types';
import { cn } from '@/lib/utils';
export function SourceCard({ source }: { source: Source }) {
  return (
    <Link href={`/sources/${encodeURIComponent(source.id)}`}
          className={cn('flex items-center gap-3 p-3 rounded border border-zinc-800 hover:border-zinc-600')}>
      {source.iconUrl
        ? // eslint-disable-next-line @next/next/no-img-element
          <img src={source.iconUrl} alt="" width={32} height={32} className="rounded" />
        : <div className="w-8 h-8 rounded bg-zinc-800" />}
      <div className="min-w-0">
        <div className="font-medium truncate">{source.displayName || source.name}</div>
        <div className="text-xs text-zinc-500">{source.lang}{source.isNsfw ? ' • NSFW' : ''}</div>
      </div>
    </Link>
  );
}
