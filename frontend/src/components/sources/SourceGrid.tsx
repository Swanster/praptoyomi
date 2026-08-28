import type { Source } from '@/lib/types';
import { SourceCard } from './SourceCard';
export function SourceGrid({ sources }: { sources: Source[] }) {
  if (sources.length === 0) return <p className="text-zinc-500 text-sm">No sources yet. Visit Browse to install.</p>;
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
      {sources.map((s) => <SourceCard key={s.id} source={s} />)}
    </div>
  );
}
