import clsx from 'clsx';
import { AnimatePresence, motion } from 'motion/react';
import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent,
  type ReactNode,
} from 'react';
import { createPortal } from 'react-dom';
import { MenuContext } from './menuContext';

export interface MenuTriggerProps {
  'aria-haspopup': 'menu';
  'aria-expanded': boolean;
  'aria-controls': string;
  onClick: () => void;
  ref: (el: HTMLElement | null) => void;
}

export interface MenuProps {
  /** Render the trigger and spread `props` onto it (button or Chip). */
  trigger: (props: MenuTriggerProps, open: boolean) => ReactNode;
  children: ReactNode;
  /** Accessible name of the menu. */
  label: string;
  align?: 'start' | 'end';
  placement?: 'bottom' | 'top';
  className?: string;
}

/** Popover menu rendered in a portal (never clipped by scroll containers). Esc, outside click and arrows work. */
export function Menu({
  trigger,
  children,
  label,
  align = 'start',
  placement = 'bottom',
  className,
}: MenuProps) {
  const [open, setOpen] = useState(false);
  const [style, setStyle] = useState<CSSProperties>({});
  // State, not a ref: the trigger's callback ref is handed to render code (React Compiler rule react-hooks/refs).
  const [triggerEl, setTriggerEl] = useState<HTMLElement | null>(null);
  const panelEl = useRef<HTMLDivElement | null>(null);
  const id = useId();

  const close = useCallback(() => {
    setOpen(false);
    triggerEl?.focus();
  }, [triggerEl]);

  const place = useCallback(() => {
    const el = triggerEl;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const s: CSSProperties = { position: 'fixed' };
    if (placement === 'bottom') s.top = r.bottom + 6;
    else s.bottom = window.innerHeight - r.top + 6;
    if (align === 'start') s.left = Math.max(8, r.left);
    else s.right = Math.max(8, window.innerWidth - r.right);
    setStyle(s);
  }, [align, placement, triggerEl]);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => {
      const t = e.target as Node;
      if (panelEl.current?.contains(t) || triggerEl?.contains(t)) return;
      setOpen(false);
    };
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        close();
      }
    };
    const onResize = () => setOpen(false);
    document.addEventListener('pointerdown', onDown);
    document.addEventListener('keydown', onKey, true);
    window.addEventListener('resize', onResize);
    // Focus the first item for keyboard users.
    const t = window.setTimeout(() => {
      panelEl.current?.querySelector<HTMLElement>('[role^="menuitem"]:not([aria-disabled="true"])')?.focus();
    }, 0);
    return () => {
      document.removeEventListener('pointerdown', onDown);
      document.removeEventListener('keydown', onKey, true);
      window.removeEventListener('resize', onResize);
      window.clearTimeout(t);
    };
  }, [open, close, triggerEl]);

  const onPanelKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp' && e.key !== 'Home' && e.key !== 'End') return;
    e.preventDefault();
    const items = Array.from(panelEl.current?.querySelectorAll<HTMLElement>('[role^="menuitem"]') ?? []);
    if (items.length === 0) return;
    const i = items.indexOf(document.activeElement as HTMLElement);
    let next = 0;
    if (e.key === 'ArrowDown') next = (i + 1) % items.length;
    else if (e.key === 'ArrowUp') next = (i - 1 + items.length) % items.length;
    else if (e.key === 'End') next = items.length - 1;
    items[next].focus();
  };

  const ctx = useMemo(() => ({ close }), [close]);
  const triggerProps: MenuTriggerProps = {
    'aria-haspopup': 'menu',
    'aria-expanded': open,
    'aria-controls': id,
    onClick: () => {
      if (!open) place();
      setOpen(!open);
    },
    ref: setTriggerEl,
  };

  return (
    <>
      {trigger(triggerProps, open)}
      {createPortal(
        <AnimatePresence>
          {open && (
            <motion.div
              ref={panelEl}
              id={id}
              role="menu"
              aria-label={label}
              onKeyDown={onPanelKey}
              initial={{ opacity: 0, scale: 0.96, y: placement === 'bottom' ? -4 : 4 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96 }}
              transition={{ duration: 0.16, ease: [0.2, 0, 0, 1] }}
              style={style}
              className={clsx(
                'z-50 min-w-48 max-w-[min(22rem,calc(100vw-16px))] overflow-hidden rounded-control border border-outline-variant bg-surface py-1.5 shadow-menu',
                'origin-top',
                className,
              )}
            >
              <MenuContext.Provider value={ctx}>{children}</MenuContext.Provider>
            </motion.div>
          )}
        </AnimatePresence>,
        document.body,
      )}
    </>
  );
}
