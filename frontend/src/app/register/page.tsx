'use client';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useAuth } from '@/lib/auth';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';

export default function RegisterPage({
  searchParams,
}: {
  searchParams?: { invite?: string };
}) {
  const router = useRouter();
  const { checkSession, isAuthenticated } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [inviteCode, setInviteCode] = useState(searchParams?.invite ?? '');
  const [allowReg, setAllowReg] = useState(true);
  const [inviteRequired, setInviteRequired] = useState(Boolean(searchParams?.invite));
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (searchParams?.invite) {
      setInviteCode(searchParams.invite);
      setInviteRequired(true);
    }
  }, [searchParams?.invite]);

  useEffect(() => {
    if (isAuthenticated) router.replace('/');
  }, [isAuthenticated, router]);

  useEffect(() => {
    let cancelled = false;
    fetch('/api/auth/registration-info')
      .then((r) => (r.ok ? r.json() : null))
      .then((info) => {
        if (!cancelled && info) {
          setAllowReg(Boolean(info.allow_registration));
          setInviteRequired(Boolean(info.invite_required) || Boolean(searchParams?.invite));
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [searchParams?.invite]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError('');
    if (password !== confirm) {
      setError('Passwords do not match');
      return;
    }
    if (password.length < 8) {
      setError('Password must be at least 8 characters');
      return;
    }
    setSubmitting(true);
    try {
      const payload: { username: string; password: string; invite_code?: string } = {
        username,
        password,
      };
      if (inviteCode.trim()) payload.invite_code = inviteCode.trim();
      const res = await fetch('/api/auth/register', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const j = await res.json().catch(() => ({}));
        const detailMsg =
          typeof j?.detail === 'string'
            ? j.detail
            : Array.isArray(j?.detail)
              ? j.detail[0]?.msg
              : undefined;
        throw new Error(j?.error?.message ?? detailMsg ?? 'Registration failed');
      }
      await checkSession();
      router.replace('/');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-8 bg-bg">
      <div className="w-full max-w-sm rounded-xl border border-line bg-surface p-6 space-y-6">
        <div className="flex items-center gap-3">
          <span className="h-9 w-9 rounded-lg bg-accent text-accent-fg font-bold text-base flex items-center justify-center shrink-0">
            K
          </span>
          <div>
            <h1 className="text-lg font-semibold leading-tight">Create an account</h1>
            <p className="text-xs text-muted">Sync your library &amp; reading progress</p>
          </div>
        </div>

        {!allowReg ? (
          <div className="rounded-lg border border-line bg-elevated/60 px-4 py-3 text-xs text-muted">
            Registration is currently disabled by the server owner.
          </div>
        ) : (
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-500">
              {error}
            </div>
          )}
          <div className="space-y-1.5">
            <Label htmlFor="username">Username</Label>
            <Input
              id="username"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              minLength={3}
              maxLength={64}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="password">Password</Label>
            <Input
              id="password"
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
              maxLength={128}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="confirm">Confirm password</Label>
            <Input
              id="confirm"
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              required
              maxLength={128}
            />
          </div>
          {inviteRequired && (
            <div className="space-y-1.5">
              <Label htmlFor="inviteCode">Invite code</Label>
              <Input
                id="inviteCode"
                autoComplete="off"
                value={inviteCode}
                onChange={(e) => setInviteCode(e.target.value)}
                required
              />
            </div>
          )}
          <Button type="submit" disabled={submitting} className="w-full">
            {submitting ? 'Creating account…' : 'Create account'}
          </Button>
        </form>
        )}

        <p className="text-xs text-muted text-center">
          Already have an account?{' '}
          <Link href="/login" className="text-fg font-medium underline underline-offset-4 hover:text-accent">
            Log in
          </Link>
        </p>
      </div>
    </div>
  );
}
