import { useEffect, useRef, useState } from 'react';
export function useIntersection<T extends Element>(opts: IntersectionObserverInit) {
  const ref = useRef<T | null>(null);
  const [visible, setVisible] = useState(false);
  useEffect(() => {
    if (!ref.current) return;
    const obs = new IntersectionObserver(([e]) => setVisible(e.isIntersecting), opts);
    obs.observe(ref.current);
    return () => obs.disconnect();
  }, [opts]);
  return { ref, visible } as const;
}
