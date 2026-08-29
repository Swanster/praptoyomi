import { getSetting, setSetting } from '@/lib/api';
export const runtime = 'edge';
import { revalidatePath } from 'next/cache';

export default async function SettingsPage() {
  const theme = (await getSetting('theme')) ?? 'dark';
  const nsfw = (await getSetting('nsfw_enabled')) === '1';

  async function setTheme(formData: FormData) {
    'use server';
    const v = String(formData.get('value') ?? 'dark');
    await setSetting('theme', v);
    revalidatePath('/settings');
  }
  async function setNsfw(formData: FormData) {
    'use server';
    const v = formData.get('value') === '1' ? '1' : '0';
    await setSetting('nsfw_enabled', v);
    revalidatePath('/settings');
  }

  return (
    <div className="p-6 space-y-6 max-w-md">
      <section>
        <h2 className="text-lg font-semibold mb-2">Theme</h2>
        <form action={setTheme} className="flex gap-2 text-sm">
          <input type="hidden" name="value" value={theme === 'dark' ? 'light' : 'dark'} />
          <button className="px-3 py-1 rounded bg-zinc-800">Switch to {theme === 'dark' ? 'light' : 'dark'}</button>
        </form>
      </section>
      <section>
        <h2 className="text-lg font-semibold mb-2">NSFW sources</h2>
        <form action={setNsfw} className="flex gap-2 text-sm">
          <input type="hidden" name="value" value={nsfw ? '0' : '1'} />
          <button className="px-3 py-1 rounded bg-zinc-800">
            {nsfw ? 'Hide NSFW sources' : 'Show NSFW sources'}
          </button>
        </form>
      </section>
    </div>
  );
}
