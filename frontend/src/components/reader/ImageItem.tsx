'use client';
import { useState } from 'react';
export function ImageItem({ url, alt }: { url: string; alt: string }) {
  const [errored, setErrored] = useState(false);
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={url} alt={alt} loading="lazy" onError={() => setErrored(true)}
         className="w-full h-auto block" />
  );
}
