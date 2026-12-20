import type { ReactNode } from 'react';

/** Heading text in the brand color (Dark Blue; white in dark mode). */
export function BrandText({ children }: { children: ReactNode }) {
  return <span className="brand-text">{children}</span>;
}
