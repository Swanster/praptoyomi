'use client';

export function PageCounter({ current, total }: { current: number; total: number }) {
  return (
    <span className="font-mono tabular-nums text-xs text-fg">
      {current} <span className="text-muted">/ {total}</span>
    </span>
  );
}
