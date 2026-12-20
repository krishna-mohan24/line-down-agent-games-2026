/**
 * Wire types for the agents service. Mirrors codebase/docs/api-contracts.md exactly (snake_case).
 * Change the contract doc first, then this file, then the backend.
 */

export type StepKind = 'tool' | 'agent';
export type StepStatus = 'running' | 'done' | 'error';

export interface Step {
  id: string;
  kind: StepKind;
  name: string;
  label: string;
  status: StepStatus;
  args?: Record<string, unknown> | null;
  summary?: string | null;
  /** Epoch milliseconds. */
  started_at: number;
  /** Epoch milliseconds. */
  ended_at?: number | null;
}

export interface Thought {
  id: string;
  stage: string;
  text: string;
}

export interface Source {
  n: number;
  title: string;
  /** Absolute URL, a repo-relative path (e.g. "JUDGING.md"), or null. Only http(s) URLs are rendered as links. */
  url: string | null;
  snippet: string;
  slug: string | null;
}

export interface Usage {
  input_tokens: number;
  output_tokens: number;
  llm_calls: number;
}

export interface ProtocolError {
  code: string;
  message: string;
  retryable: boolean;
}

export interface SessionEventData {
  session_id: string;
  title: string;
}
export interface TextEventData {
  delta: string;
}
export interface SourcesEventData {
  items: Source[];
}
export interface SuggestionEventData {
  next_prompt: string;
}
/**
 * Structured tool result shown by a UI renderer picked by `kind` (ADR 009). `data` is the tool result verbatim,
 * never model text. `id` is the id of the tool step that produced it. Unknown kinds are ignored by the UI.
 */
export interface Card {
  id: string;
  kind: string;
  data: unknown;
}
export type CardEventData = Card;

export type ExposureVerdict = 'exposed' | 'cannot_rule_out' | 'not_exposed';

export interface GraphNode {
  id: string;
  /** "site", "company", "part" or "vehicle". */
  kind: string;
  name: string;
}

export interface ExposureLink {
  from: string;
  to: string;
  kind: string;
  material?: string | null;
  /** e.g. "erp" or "document". */
  source?: string | null;
  /** Evidence for an ERP-sourced link, e.g. "ERP sourcing record SR-1042". */
  source_ref?: string | null;
  /** Set when the link was confirmed from a document proposal. */
  proposal_id?: string | null;
}

export interface ExposurePath {
  /** Site → … → vehicle, in that order. */
  nodes: GraphNode[];
  /** links[i] joins nodes[i] and nodes[i + 1]. */
  links: ExposureLink[];
}

export interface ExposureUnknown {
  id?: string;
  name: string;
  reason: string;
  /** 1 = supplies the part directly. Absent or null for a vehicle with no parts recorded. */
  tier?: number | null;
  /** The part that puts the supplier in the vehicle's tree, and the tier-1 supplier it sits under. */
  part?: string | null;
  tier1?: string | null;
  /** That part's runway in production days; null or absent means "no runway data". */
  runway_days?: number | null;
  single_source?: boolean | null;
}

/** GET /api/graph/unknowns: one page of the full ranked list. */
export interface UnknownsPage {
  total: number;
  offset: number;
  items: ExposureUnknown[];
  next_offset: number | null;
}

export interface ExposureCheckedVehicle {
  id?: string;
  name: string;
  verdict: ExposureVerdict;
}

/** POST /api/graph/exposure response = the `data` of an `exposure` card. */
export interface ExposureResult {
  site?: {
    query: string;
    id: string | null;
    name: string | null;
    /** How the name relates to the map (BR1d). Absent from an older backend. */
    match?: 'exact' | 'similar' | 'none';
    /** `none`: the nearest site names; `similar`: the other close names. Offered, never used. */
    candidates?: string[];
  } | null;
  vehicle?: { id?: string; name: string } | null;
  verdict: ExposureVerdict;
  paths?: ExposurePath[];
  /** The shortlist, most urgent first. It is the complete list only when `unknowns_total` equals its length. */
  unknowns?: ExposureUnknown[];
  unknowns_total?: number;
  checked_vehicles?: ExposureCheckedVehicle[];
}

export interface RunwayShipment {
  qty: number;
  /** Production day the shipment arrives. */
  eta_day: number;
}

export interface RunwayPart {
  part: string;
  part_ref?: string | null;
  on_hand: number | null;
  daily_usage: number | null;
  /** Shipments that arrive before the part runs out (counted in the runway). */
  in_transit_counted: RunwayShipment[];
  /** Shipments that arrive after stock-out (not counted). */
  in_transit_excluded: RunwayShipment[];
  /** Production days, one decimal; null when an input is missing (F4: no estimate). */
  days: number | null;
  /** Names of the missing inputs: "on_hand", "build_rate" or "qty_per_vehicle". */
  missing: string[];
}

/** GET /api/erp/runway response = the `data` of a `runway` card (product BR5, BR6). */
export interface RunwayResult {
  vehicle: string;
  site: string;
  /** "production_days" (5 per week). */
  unit: string;
  parts: RunwayPart[];
  line: { name: string; days: number | null; limiting_part: string | null } | null;
  revenue_weekly_usd: number | null;
  revenue_counted_once: boolean;
  /** e.g. "supplier-held stock". */
  excludes: string | null;
  /** "no confirmed exposure" when no path exists; otherwise may name the parts left out of the line value. */
  note: string | null;
}

/** POST /api/documents → 201 (new) or 200 (same bytes: deduplicated). */
export interface UploadedDocument {
  id: string;
  filename: string;
  mime: string;
  page_count: number;
  deduplicated: boolean;
}

export interface EntityCandidate {
  id: string;
  name: string;
  kind?: string;
}

/** One link proposed from a document page (BL-003). Not used in any answer until approved (BL-005). */
export interface LinkProposal {
  id: string;
  page_no: number;
  kind: string;
  src_raw: string;
  dst_raw: string;
  part_raw?: string | null;
  material?: string | null;
  src_id?: string | null;
  dst_id?: string | null;
  part_id?: string | null;
  /** "proposed" or "needs_clarification" (later also decided statuses). */
  status: string;
  candidates?: EntityCandidate[];
  evidence_quote?: string | null;
  /** [ymin, xmin, ymax, xmax], normalized to 0–1000; null when only the quote is known. */
  evidence_box?: [number, number, number, number] | null;
  confidence?: number | null;
  extracted_by_model?: string | null;
}

/** POST /api/proposals/decisions (BL-005): a person's approve or reject, one result per item. */
export type DecisionKind = 'approve' | 'reject';
export type DecisionOutcome =
  | 'approved'
  | 'rejected'
  | 'already_decided'
  | 'already_in_map'
  | 'needs_resolution'
  | 'invalid_resolution'
  | 'not_found';

export interface DecisionRequestItem {
  proposal_id: string;
  decision: DecisionKind;
  resolution?: { part_id: string };
  upstream_complete?: boolean;
}

export interface DecisionResultItem {
  proposal_id: string;
  result: DecisionOutcome;
  status?: string | null;
  edge_id?: string | null;
  created_nodes?: string[];
}

export interface DecisionResponse {
  items: DecisionResultItem[];
  counts: Record<string, number>;
}

export interface ProposalPage {
  n: number;
  /** "typed", "handwritten", "low_quality" or "blank". */
  route: string;
  model: string;
  reason: string;
  latency_ms?: number | null;
  est_cost_usd?: number | null;
  escalated?: boolean;
}

/** The `doc_extract_links` tool result = the `data` of a `link_proposals` card. */
export interface LinkProposalsResult {
  document_id: string;
  filename: string;
  pages: ProposalPage[];
  items: LinkProposal[];
  unreadable_pages?: number[];
  dropped?: { invented_company?: number; invalid?: number } | null;
}

/** One supplier obligation from the `obligations` card; `quote` is a verbatim substring of the clause (C4). */
export interface ObligationItem {
  supplier: { id?: string; name: string };
  obligation: string;
  clause_no: string;
  heading?: string;
  quote: string;
  verified?: boolean;
}

/** The `contract_obligations` tool result = the `data` of an `obligations` card. Only `items` is required. */
export interface ObligationsResult {
  site?: string;
  vehicle?: string | null;
  contract?: { title?: string; version?: string } | null;
  suppliers?: { id?: string; name: string }[];
  items: ObligationItem[];
  no_clause?: { topic: string; note?: string }[];
  dropped_unverified?: number;
}

/** The notice object of POST /api/notices = the `data` of a `notice_draft` card. */
export interface Notice {
  id: string;
  session_id?: string;
  site?: string;
  supplier?: { id?: string; name: string };
  body: string;
  clauses?: { clause_no: string; heading?: string }[];
  status?: 'draft' | 'approved' | string;
  label?: string;
  approved_at?: string | null;
  created_at?: string;
}

export interface DoneEventData {
  message_id: string;
  usage: Usage;
  latency_ms: number;
  model: string;
}

/** One event of POST /agents/chat/stream, discriminated by the SSE `event:` name. */
export type ChatEvent =
  | { type: 'session'; data: SessionEventData }
  | { type: 'thought'; data: Thought }
  | { type: 'step'; data: Step }
  | { type: 'text'; data: TextEventData }
  | { type: 'card'; data: CardEventData }
  | { type: 'sources'; data: SourcesEventData }
  | { type: 'suggestion'; data: SuggestionEventData }
  | { type: 'done'; data: DoneEventData }
  | { type: 'error'; data: ProtocolError };

export type ChatEventType = ChatEvent['type'];

export const CHAT_EVENT_TYPES: readonly ChatEventType[] = [
  'session',
  'thought',
  'step',
  'text',
  'card',
  'sources',
  'suggestion',
  'done',
  'error',
];

export interface ChatStreamRequest {
  agent_id: string;
  session_id: string | null;
  user_id: string;
  /** 1–4000 characters. */
  message: string;
  /** 0–5 ids from POST /api/documents (BL-003). Optional; the server defaults to []. */
  document_ids?: string[];
}

export interface StarterPrompt {
  title: string;
  prompt: string;
}

export interface AgentTool {
  name: string;
  label: string;
  description: string;
}

export interface AgentCard {
  id: string;
  name: string;
  description: string;
  /** Icon name (snake_case, e.g. "support_agent"); the UI maps it to a Lucide stroke icon. */
  icon: string;
  model: string;
  starter_prompts: StarterPrompt[];
  tools: AgentTool[];
}

export interface SessionSummary {
  id: string;
  agent_id: string;
  title: string;
  updated_at: string;
}

export interface StoredUserMessage {
  id: string;
  role: 'user';
  text: string;
  created_at: string;
}

export interface StoredAssistantMessage {
  id: string;
  role: 'assistant';
  text: string;
  steps?: Step[];
  cards?: Card[];
  sources?: Source[];
  suggestion?: string | null;
  created_at: string;
}

export interface SessionDetail {
  id: string;
  agent_id: string;
  title: string;
  messages: Array<StoredUserMessage | StoredAssistantMessage>;
}

export interface ItemsResponse<T> {
  items: T[];
}

export interface FeedbackRequest {
  session_id: string;
  message_id: string;
  user_id: string;
  rating: 1 | -1;
  comment: string | null;
}

// --- AI Activity (BL-006): GET /api/activity?session_id= ---------------------------------------------------------

/** One model call of a chat turn. Costs are estimates from list prices, not a bill. */
export interface ActivityCall {
  id: string;
  message_id: string;
  /** What the call was for, e.g. `orchestrator`, `doc_triage`, `doc_extract`, `clauses`, `notice_draft`. */
  purpose: string;
  model: string;
  /** The routing choice, e.g. `agent`, `light`, `typed`, `handwritten`, `strong`. */
  route: string;
  /** Why that model (BR10). */
  reason: string;
  escalated: boolean;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  cost_usd: number;
  baseline_cost_usd: number;
  created_at: string;
}

export interface ActivityTotals {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  /** The calls' times added up; calls that ran side by side count each. */
  latency_ms: number;
  cost_usd: number;
  /** The same tokens priced at the strong model. */
  baseline_cost_usd: number;
  saving_usd: number;
  /** Null when there is nothing to compare. */
  saving_pct: number | null;
  estimated: boolean;
}

export interface ActivityPage {
  items: ActivityCall[];
  totals: ActivityTotals;
  next_cursor: string | null;
}
