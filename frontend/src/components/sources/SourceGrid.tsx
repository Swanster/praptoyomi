import Link from 'next/link';
import type { Source } from '@/lib/types';
import { SourceCard } from './SourceCard';

export function SourceGrid({ sources }: { sources: Source[] }) {
  if (sources.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-line bg-surface/50 p-6 text-sm text-muted">
        No sources installed yet.{' '}
        <Link href="/browse" className="text-fg font-medium underline underline-offset-4 hover:text-accent">
          Browse catalog
        </Link>
      </div>
    );
  }
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
      {sources.map((s) => (
        <SourceCard key={s.id} source={s} />
      ))}
    </div>
  );
}
