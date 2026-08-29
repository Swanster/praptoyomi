import { listSources, getSetting } from '@/lib/api';
export const runtime = 'edge';
import { SourceGrid } from '@/components/sources/SourceGrid';
import Link from 'next/link';

export default async function SourcesPage({ searchParams }: { searchParams: { lang?: string; nsfw?: string } }) {
  const nsfwSetting = await getSetting('nsfw_enabled');
  const nsfw = searchParams.nsfw === '1' || (searchParams.nsfw === undefined && nsfwSetting === '1');
  const lang = searchParams.lang ?? '';
  const data = await listSources({ lang: lang || undefined, nsfw });
  const sources = data.sources.nodes;
  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Installed Sources</h2>
        <Link href="/browse" className="text-sm underline">Install more</Link>
      </div>
      <form className="flex gap-2 text-sm" action="/sources">
        <select name="lang" defaultValue={lang} className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded">
          <option value="">All languages</option>
          <option value="en">English</option>
          <option value="id">Indonesian</option>
          <option value="ja">Japanese</option>
        </select>
        <label className="flex items-center gap-1">
          <input type="checkbox" name="nsfw" value="1" defaultChecked={nsfw} /> NSFW
        </label>
        <button className="px-2 py-1 rounded bg-zinc-800">Apply</button>
      </form>
      <SourceGrid sources={sources} />
    </div>
  );
}
