'use client';
import { useEffect, useState } from 'react';
export function PageCounter({ current, total }: { current: number; total: number }) {
  const [show, setShow] = useState(true);
  useEffect(() => {
    const t = setTimeout(() => setShow(false), 1000);
    return () => clearTimeout(t);
  }, [current]);
  if (!show) return null;
  return (
    <div className="fixed right-3 bottom-3 bg-black/60 text-white text-xs px-2 py-1 rounded">
      {current} / {total}
    </div>
  );
}
