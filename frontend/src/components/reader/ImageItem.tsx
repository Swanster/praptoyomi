'use client';
import { useState } from 'react';

export function ImageItem({
  url,
  alt,
  eager = false,
  onSettled,
}: {
  url: string;
  alt: string;
  eager?: boolean;
  onSettled?: () => void;
}) {
  const [errored, setErrored] = useState(false);
  const [retryKey, setRetryKey] = useState(0);

  if (errored) {
    return (
      <div className="w-full min-h-[240px] flex flex-col items-center justify-center gap-2 bg-surface border border-line rounded-lg p-4 text-xs text-muted">
        <span>Failed to load {alt}</span>
        <button
          type="button"
          onClick={(e) => {
            e.stopPropagation();
            setErrored(false);
            setRetryKey((k) => k + 1);
          }}
          className="px-3 py-1.5 rounded-lg bg-elevated border border-line text-fg hover:border-muted/60"
        >
          Retry
        </button>
      </div>
    );
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      key={retryKey}
      src={url}
      alt={alt}
      loading={eager ? 'eager' : 'lazy'}
      onLoad={() => onSettled?.()}
      onError={() => {
        setErrored(true);
        onSettled?.();
      }}
      className="w-full h-auto block select-none"
    />
  );
}
