import clsx from 'clsx';
import {
  ArrowDown,
  AudioLines,
  Banknote,
  Bot,
  Briefcase,
  Building2,
  Calendar,
  ChartColumn,
  Check,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  CircleCheck,
  CircleDashed,
  CircleHelp,
  ClipboardList,
  Compass,
  Copy,
  CornerDownRight,
  Database,
  EllipsisVertical,
  ExternalLink,
  Factory,
  FileSearch,
  FileText,
  GraduationCap,
  Headset,
  HeartPulse,
  Info,
  Keyboard,
  Landmark,
  Languages,
  LayoutGrid,
  Lightbulb,
  ListChecks,
  Lock,
  LogOut,
  MapPin,
  Menu,
  MessageSquare,
  Mic,
  Moon,
  NotebookPen,
  Package,
  Paperclip,
  Pencil,
  PiggyBank,
  Receipt,
  RotateCw,
  Search,
  SendHorizontal,
  Settings,
  ShieldCheck,
  Square,
  SquarePen,
  Stethoscope,
  Sun,
  SunMoon,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  TriangleAlert,
  TrendingUp,
  Truck,
  User,
  Users,
  WifiOff,
  Wrench,
  X,
  type LucideIcon,
} from 'lucide-react';
import { DynamicIcon, iconNames, type IconName } from 'lucide-react/dynamic';

/**
 * How a name becomes an icon (the agents service sends the agent card's `icon`, e.g. "support_agent"):
 *   1. names in ICONS below (the app's own icons and common Material Symbols names) render immediately;
 *   2. otherwise any Lucide icon name (https://lucide.dev/icons), in kebab-case or snake_case, e.g.
 *      "shopping-cart" or "shopping_cart", is loaded on demand as its own small chunk;
 *   3. anything else renders the neutral Bot icon.
 * So a new agent needs no frontend change to get its icon.
 */
const ICONS: Record<string, LucideIcon> = {
  account_balance: Landmark,
  analytics: ChartColumn,
  apps: LayoutGrid,
  arrow_downward: ArrowDown,
  arrow_drop_down: ChevronDown,
  article: FileText,
  attach_file: Paperclip,
  assignment: ClipboardList,
  brightness_auto: SunMoon,
  build: Wrench,
  business: Building2,
  calendar_month: Calendar,
  chat: MessageSquare,
  check: Check,
  check_circle: CircleCheck,
  chevron_right: ChevronRight,
  close: X,
  content_copy: Copy,
  dark_mode: Moon,
  delete: Trash2,
  description: FileText,
  edit: Pencil,
  edit_note: NotebookPen,
  edit_square: SquarePen,
  error: CircleAlert,
  event: Calendar,
  expand_more: ChevronDown,
  explore: Compass,
  factory: Factory,
  graphic_eq: AudioLines,
  help: CircleHelp,
  groups: Users,
  health_and_safety: HeartPulse,
  info: Info,
  insights: TrendingUp,
  inventory: Package,
  keyboard: Keyboard,
  light_mode: Sun,
  lightbulb: Lightbulb,
  local_shipping: Truck,
  lock: Lock,
  logout: LogOut,
  medical_services: Stethoscope,
  menu: Menu,
  mic: Mic,
  more_vert: EllipsisVertical,
  open_in_new: ExternalLink,
  page_info: Info,
  payments: Banknote,
  pending: CircleDashed,
  person: User,
  place: MapPin,
  policy: ShieldCheck,
  query_stats: ChartColumn,
  receipt_long: Receipt,
  refresh: RotateCw,
  savings: PiggyBank,
  school: GraduationCap,
  search: Search,
  send: SendHorizontal,
  settings: Settings,
  smart_toy: Bot,
  stop: Square,
  storage: Database,
  subdirectory_arrow_right: CornerDownRight,
  summarize: FileSearch,
  support_agent: Headset,
  task_alt: ListChecks,
  thumb_down: ThumbsDown,
  thumb_up: ThumbsUp,
  translate: Languages,
  warning: TriangleAlert,
  travel_explore: Search,
  wifi_off: WifiOff,
  work: Briefcase,
};

const LUCIDE_NAMES = new Set<string>(iconNames);

function lucideName(name: string): IconName | null {
  const kebab = name.trim().toLowerCase().replace(/_/g, '-');
  return LUCIDE_NAMES.has(kebab) ? (kebab as IconName) : null;
}

/** True when `name` is in the static map (rendered with no extra request). */
export function hasIcon(name: string): boolean {
  return Object.hasOwn(ICONS, name);
}

/** True when `name` resolves to a real icon, statically or as a Lucide name (otherwise <Icon> shows Bot). */
export function resolvesIcon(name: string): boolean {
  return hasIcon(name) || lucideName(name) !== null;
}

export interface IconProps {
  /** Icon name, e.g. "add", "thumb_up" (see the map above). */
  name: string;
  size?: number;
  /** Toggled-on look: the stroke icon gets a light fill in the current color. */
  filled?: boolean;
  className?: string;
}

/** Neutral stroke icon (Lucide). Decorative: label the parent control. */
export function Icon({ name, size = 24, filled = false, className }: IconProps) {
  const props = {
    'aria-hidden': true,
    focusable: false,
    size,
    strokeWidth: size <= 16 ? 2 : 1.75,
    fill: filled ? 'currentColor' : 'none',
    fillOpacity: filled ? 0.18 : undefined,
    className: clsx('shrink-0 select-none', className),
  } as const;

  const Static = ICONS[name];
  if (Static) return <Static {...props} />;

  const lucide = lucideName(name);
  if (lucide) {
    // Same-size blank while the icon's chunk loads, so the layout does not shift.
    return (
      <DynamicIcon
        name={lucide}
        {...props}
        fallback={() => (
          <span aria-hidden="true" className="inline-block shrink-0" style={{ width: size, height: size }} />
        )}
      />
    );
  }
  return <Bot {...props} />;
}
