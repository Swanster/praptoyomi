'use client';
import { useEffect } from 'react';
import { useAuth } from '@/lib/auth';

export function AuthBootstrap() {
  useEffect(() => {
    useAuth.getState().checkSession();
  }, []);
  return null;
}
