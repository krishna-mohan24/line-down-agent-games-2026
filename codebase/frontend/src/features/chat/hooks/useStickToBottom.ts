import { useCallback, useEffect, useRef, useState } from 'react';

const THRESHOLD = 96;

/**
 * Keeps a scroll container pinned to the bottom while content grows (streaming), unless the user
 * has scrolled up. Returns refs for the scroll container and its content, plus a jump-to-bottom action.
 */
export function useStickToBottom<C extends HTMLElement, I extends HTMLElement>() {
  const containerRef = useRef<C | null>(null);
  const contentRef = useRef<I | null>(null);
  const stuck = useRef(true);
  const [atBottom, setAtBottom] = useState(true);

  const scrollToBottom = useCallback((behavior: ScrollBehavior = 'smooth') => {
    const el = containerRef.current;
    if (!el) return;
    stuck.current = true;
    el.scrollTo({ top: el.scrollHeight, behavior });
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    const content = contentRef.current;
    if (!el || !content) return;

    const onScroll = () => {
      const bottom = el.scrollHeight - el.scrollTop - el.clientHeight <= THRESHOLD;
      stuck.current = bottom;
      setAtBottom(bottom);
    };
    el.addEventListener('scroll', onScroll, { passive: true });

    let ro: ResizeObserver | null = null;
    if (typeof ResizeObserver !== 'undefined') {
      ro = new ResizeObserver(() => {
        if (stuck.current) el.scrollTop = el.scrollHeight;
        else onScroll();
      });
      ro.observe(content);
    }
    return () => {
      el.removeEventListener('scroll', onScroll);
      ro?.disconnect();
    };
  }, []);

  return { containerRef, contentRef, atBottom, scrollToBottom };
}
