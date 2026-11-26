'use client';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { listSources, getSetting } from '@/lib/api.client';
import { SourceGrid } from '@/components/sources/SourceGrid';
import Link from 'next/link';
import type { Source } from '@/lib/types';

export default function SourcesPage({ searchParams }: { searchParams: { lang?: string; nsfw?: string } }) {
  const router = useRouter();
  const [sources, setSources] = useState<Source[]>([]);
  const [lang, setLang] = useState(searchParams.lang ?? '');
  const [nsfw, setNsfw] = useState(searchParams.nsfw === '1');
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setError('');
      try {
        const nextLang = searchParams.lang ?? '';
        const resolvedNsfw =
          searchParams.nsfw === '1' || searchParams.nsfw === '0'
            ? searchParams.nsfw === '1'
            : (await getSetting('nsfw_enabled')) === '1';
        if (cancelled) return;
        setLang(nextLang);
        setNsfw(resolvedNsfw);
        const data = await listSources({ lang: nextLang || undefined, nsfw: resolvedNsfw });
        if (!cancelled) setSources(data.sources.nodes);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load sources');
          setSources([]);
        }
      }
    })();
    return () => { cancelled = true; };
  }, [searchParams.lang, searchParams.nsfw]);

  function handleApply(e: React.FormEvent) {
    e.preventDefault();
    const params = new URLSearchParams();
    if (lang) params.set('lang', lang);
    params.set('nsfw', nsfw ? '1' : '0');
    router.push(`/sources?${params.toString()}`);
  }

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Installed Sources</h2>
        <Link href="/browse" className="text-sm underline">Install more</Link>
      </div>
      <form className="flex gap-2 text-sm" onSubmit={handleApply}>
        <select
          name="lang"
          value={lang}
          onChange={(e) => setLang(e.target.value)}
          className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded"
        >
          <option value="">All languages</option>
          <option value="en">English</option>
          <option value="id">Indonesian</option>
          <option value="ja">Japanese</option>
        </select>
        <label className="flex items-center gap-1">
          <input
            type="checkbox"
            name="nsfw"
            value="1"
            checked={nsfw}
            onChange={(e) => setNsfw(e.target.checked)}
          /> NSFW
        </label>
        <button className="px-2 py-1 rounded bg-zinc-800">Apply</button>
      </form>
      {error && <p className="text-red-500 text-sm">{error}</p>}
      <SourceGrid sources={sources} />
    </div>
  );
}
