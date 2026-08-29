import { browseCatalog, installExtension, syncCatalog } from '@/lib/api';
export const runtime = 'edge';
import { revalidatePath } from 'next/cache';

export default async function BrowsePage({ searchParams }: { searchParams: { q?: string; language?: string } }) {
  let sources: Awaited<ReturnType<typeof browseCatalog>> = [];
  try { sources = await browseCatalog({ q: searchParams.q, language: searchParams.language }); } catch { sources = []; }

  async function syncAction() { 'use server'; await syncCatalog(); revalidatePath('/browse'); }
  async function installAction(formData: FormData) {
    'use server';
    const pkg = String(formData.get('pkg') ?? '');
    if (!pkg) return;
    await installExtension(pkg);
    revalidatePath('/browse');
  }

  return (
    <div className="p-6 space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Browse Keiyoushi Catalog</h2>
        <form action={syncAction}>
          <button className="px-3 py-1 rounded bg-zinc-800 text-sm">Sync catalog</button>
        </form>
      </div>
      <form className="flex gap-2 text-sm" action="/browse">
        <input name="q" defaultValue={searchParams.q ?? ''} placeholder="Search…"
               className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded" />
        <input name="language" defaultValue={searchParams.language ?? ''} placeholder="lang (en,id,...)"
               className="bg-zinc-900 border border-zinc-800 px-2 py-1 rounded" />
        <button className="px-2 py-1 rounded bg-zinc-800">Filter</button>
      </form>
      {sources.length === 0 ? (
        <p className="text-zinc-500 text-sm">No installable sources (or catalog not synced yet).</p>
      ) : (
        <ul className="divide-y divide-zinc-800">
          {sources.map((s) => (
            <li key={`${s.package_name}-${s.id}`} className="flex items-center justify-between py-2">
              <div>
                <div className="font-medium">{s.name}</div>
                <div className="text-xs text-zinc-500">{s.package_name} • {s.language} • {s.content_warning}</div>
              </div>
              <form action={installAction}>
                <input type="hidden" name="pkg" value={s.package_name} />
                <button className="px-2 py-1 rounded bg-zinc-800 text-sm">Install</button>
              </form>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
