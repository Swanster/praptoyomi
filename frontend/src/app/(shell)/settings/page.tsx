'use client';
import { useEffect, useState } from 'react';
import {
  createInvite,
  getSetting,
  listInvites,
  revokeInvite,
  setSetting,
  type CreatedInvite,
  type InviteSummary,
} from '@/lib/api.client';
import { useAuth } from '@/lib/auth';
import { useUiStore, type Theme } from '@/stores/ui';
import { Button } from '@/components/ui/button';

export default function SettingsPage() {
  const { user } = useAuth();
  const isAdmin = Boolean(user?.is_admin);
  const theme = useUiStore((s) => s.theme);
  const setTheme = useUiStore((s) => s.setTheme);
  const installPrompt = useUiStore((s) => s.installPrompt);
  const setInstallPrompt = useUiStore((s) => s.setInstallPrompt);

  const [nsfw, setNsfwState] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const [invites, setInvites] = useState<InviteSummary[]>([]);
  const [maxUses, setMaxUses] = useState('1');
  const [expiresHours, setExpiresHours] = useState('24');
  const [creatingInvite, setCreatingInvite] = useState(false);
  const [latestInvite, setLatestInvite] = useState<CreatedInvite | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [t, n] = await Promise.all([getSetting('theme'), getSetting('nsfw_enabled')]);
        if (!cancelled) {
          if (t === 'light' || t === 'dark') setTheme(t as Theme);
          setNsfwState(n === '1');
        }
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Failed to load settings');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [setTheme]);

  useEffect(() => {
    if (!isAdmin) return;
    let cancelled = false;
    listInvites()
      .then((rows) => {
        if (!cancelled) setInvites(rows);
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [isAdmin]);

  async function handleCreateInvite() {
    setError('');
    setCreatingInvite(true);
    setCopied(false);
    try {
      const exp = expiresHours === 'never' ? null : Number(expiresHours);
      const created = await createInvite({
        max_uses: Number(maxUses),
        expires_in_hours: exp,
      });
      setLatestInvite(created);
      setInvites((prev) => [created, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create invite');
    } finally {
      setCreatingInvite(false);
    }
  }

  async function handleRevokeInvite(id: number) {
    setError('');
    try {
      await revokeInvite(id);
      setInvites((prev) =>
        prev.map((it) => (it.id === id ? { ...it, revoked_at: new Date().toISOString() } : it))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to revoke invite');
    }
  }

  function inviteUrlFor(code: string): string {
    if (typeof window === 'undefined') return `/register?invite=${encodeURIComponent(code)}`;
    return `${window.location.origin}/register?invite=${encodeURIComponent(code)}`;
  }

  async function handleCopyInvite(code: string) {
    try {
      await navigator.clipboard.writeText(inviteUrlFor(code));
      setCopied(true);
    } catch {
      setCopied(false);
    }
  }

  async function saveSetting(key: string, value: string, onSuccess: () => void) {
    setError('');
    setSaving(true);
    try {
      await setSetting(key, value);
      onSuccess();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save setting');
    } finally {
      setSaving(false);
    }
  }

  function handleTheme() {
    const next: Theme = theme === 'dark' ? 'light' : 'dark';
    return saveSetting('theme', next, () => setTheme(next));
  }

  function handleNsfw() {
    const next = nsfw ? '0' : '1';
    return saveSetting('nsfw_enabled', next, () => setNsfwState(next === '1'));
  }

  async function handleInstallPwa() {
    if (!installPrompt) return;
    await installPrompt.prompt();
    const choice = await installPrompt.userChoice;
    if (choice.outcome === 'accepted') setInstallPrompt(null);
  }

  return (
    <div className="max-w-lg mx-auto p-4 md:p-6 space-y-4">
      <div>
        <h2 className="text-lg font-semibold">Settings</h2>
        <p className="text-xs text-muted">Display &amp; catalog preferences</p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-500">
          {error}
        </div>
      )}

      <section className="rounded-xl border border-line bg-surface p-4 flex items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-medium">Appearance</h3>
          <p className="text-xs text-muted">
            Current theme: <span className="font-mono">{theme}</span>
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          disabled={loading || saving}
          onClick={handleTheme}
        >
          Switch to {theme === 'dark' ? 'light' : 'dark'}
        </Button>
      </section>

      <section className="rounded-xl border border-line bg-surface p-4 flex items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-medium">NSFW sources</h3>
          <p className="text-xs text-muted">Default visibility on the Sources list</p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          disabled={loading || saving}
          onClick={handleNsfw}
        >
          {nsfw ? 'Hide NSFW' : 'Show NSFW'}
        </Button>
      </section>

      {installPrompt && (
        <section className="rounded-xl border border-line bg-surface p-4 flex items-center justify-between gap-4">
          <div>
            <h3 className="text-sm font-medium">Install Komik App</h3>
            <p className="text-xs text-muted">Add Komik to your home screen for fullscreen reading</p>
          </div>
          <Button size="sm" onClick={handleInstallPwa}>
            Install
          </Button>
        </section>
      )}

      {isAdmin && (
        <section className="rounded-xl border border-line bg-surface p-4 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-medium">Friend Invite Codes</h3>
              <p className="text-xs text-muted">Generate invite links so friends can register as readers</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Max uses"
                value={maxUses}
                onChange={(e) => setMaxUses(e.target.value)}
                className="h-8 bg-bg border border-line text-fg px-2 rounded-lg text-xs"
              >
                <option value="1">1 use</option>
                <option value="5">5 uses</option>
                <option value="10">10 uses</option>
              </select>
              <select
                aria-label="Expiration"
                value={expiresHours}
                onChange={(e) => setExpiresHours(e.target.value)}
                className="h-8 bg-bg border border-line text-fg px-2 rounded-lg text-xs"
              >
                <option value="24">24h</option>
                <option value="168">7 days</option>
                <option value="never">Never</option>
              </select>
              <Button size="sm" onClick={handleCreateInvite} disabled={creatingInvite}>
                {creatingInvite ? 'Generating…' : 'Generate'}
              </Button>
            </div>
          </div>

          {latestInvite && (
            <div className="rounded-lg border border-accent/40 bg-elevated/60 p-3 space-y-2">
              <div className="text-xs font-medium">New invite link (shown once):</div>
              <div className="flex items-center gap-2">
                <code className="flex-1 text-[11px] font-mono bg-bg border border-line rounded px-2 py-1.5 truncate">
                  {inviteUrlFor(latestInvite.code)}
                </code>
                <Button size="sm" variant="secondary" onClick={() => handleCopyInvite(latestInvite.code)}>
                  {copied ? 'Copied' : 'Copy'}
                </Button>
              </div>
            </div>
          )}

          {invites.length > 0 && (
            <ul className="divide-y divide-line border border-line rounded-lg overflow-hidden">
              {invites.map((inv) => {
                const exhausted = inv.uses_count >= inv.max_uses;
                const expired = Boolean(inv.expires_at && new Date(`${inv.expires_at}Z`) <= new Date());
                const inactive = Boolean(inv.revoked_at) || exhausted || expired;
                const status = inv.revoked_at
                  ? 'Revoked'
                  : exhausted
                    ? 'Used'
                    : expired
                      ? 'Expired'
                      : 'Active';
                return (
                  <li key={inv.id} className="flex items-center justify-between gap-3 px-3 py-2 text-xs">
                    <div className="min-w-0">
                      <div className="font-mono">
                        {inv.code_prefix}…{' '}
                        <span className="text-muted">
                          ({inv.uses_count}/{inv.max_uses} uses · {status})
                        </span>
                      </div>
                      {inv.expires_at && (
                        <div className="text-[11px] text-muted">Expires UTC: {inv.expires_at}</div>
                      )}
                    </div>
                    {!inactive && (
                      <Button size="sm" variant="secondary" onClick={() => handleRevokeInvite(inv.id)}>
                        Revoke
                      </Button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
