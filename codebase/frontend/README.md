# frontend/ — Miracle Assistant

The team's web UI: a chat app with the familiar enterprise-assistant layout, styled in Miracle's corporate brand
(Poppins, the Miracle blue palette, Lucide stroke icons), built with React 19, Vite, Tailwind CSS 4 and `motion`. It talks to two services through relative paths:

- `/agents/*`: the agents service. It streams chat turns over Server-Sent Events and serves sessions and the agent list.
- `/api/*`: the backend REST API, used here for feedback.

It builds to static files in `dist/`, which are served from a Cloud Storage bucket behind the HTTPS load balancer.
The load balancer routes `/api` and `/agents` to Cloud Run, so there is no CORS to configure and no absolute URLs.

**What you get:**

- A collapsible nav (rail ↔ drawer) with New chat, Agents and Recent chats.
- A theme-aware Miracle logo.
- A brand-colored greeting with suggested prompts.
- A bordered composer:
  - auto-grows; Enter sends; the Send button turns into Stop while streaming;
  - a Tools menu listing what the agent can call, and a mic where the browser supports speech input;
  - the agent's suggested next question shows as the placeholder; **Tab** or **→** accepts it.
- A **Show thinking** panel. It interleaves the narrated plan with the real tool steps (spinner → check, duration,
  args) and collapses on its own once the answer starts.
- Streaming markdown with code highlighting and `[n]` citation chips, plus a Sources side panel.
- Feedback, copy, regenerate, and diagnostic info (tokens, latency, model, ids).
- A follow-up chip, error cards with Retry, an agents gallery at `/explore`, and light / dark / system themes.
- Reduced-motion support and keyboard shortcuts.

## Run locally

**With the whole stack** (recommended): from `codebase/`, run `docker compose up`, then open http://localhost:5173
and sign in with the access password (`local-dev-password` locally; see "Access control" in `../README.md`).
Compose sets the dev-server proxy targets to the `backend` and `agents` containers.

**Frontend only** (Node 22.12+):

```bash
cd codebase/frontend
npm install
npm run dev          # http://localhost:5173, proxies /api → :8080 and /agents → :8081
```

| Script                                           | What it does                                          |
| ------------------------------------------------ | ----------------------------------------------------- |
| `npm run dev`                                    | Vite dev server with the proxy                        |
| `npm run build`                                  | `tsc -b && vite build` → `dist/`                      |
| `npm run preview`                                | serve `dist/` locally (same proxy)                    |
| `npm run lint` / `typecheck` / `test` / `format` | ESLint 9 flat config / TypeScript / Vitest / Prettier |

## Environment variables

Copy `.env.example` to `.env` if you need to change anything. Values are inlined at **build time**. Never put
secrets here: everything in the bundle is public.

| Variable             | Default                 | Purpose                                                                          |
| -------------------- | ----------------------- | -------------------------------------------------------------------------------- |
| `VITE_API_BASE`      | `/api`                  | Backend REST base path                                                           |
| `VITE_AGENTS_BASE`   | `/agents`               | Agents service base path                                                         |
| `VITE_DEFAULT_AGENT` | `blast_radius`          | Agent selected on first visit                                                    |
| `VITE_PROXY_API`     | `http://localhost:8080` | Dev-server proxy target for `/api` (shell/compose env, read by `vite.config.ts`) |
| `VITE_PROXY_AGENTS`  | `http://localhost:8081` | Dev-server proxy target for `/agents`                                            |

The anonymous user id is a random UUID kept in `localStorage` (`src/lib/userId.ts`). There is no sign-in in the
baseline.

## Folder structure

```
src/
├── main.tsx                  # fonts, global CSS, mounts <App/>
├── app/                      # App (providers + router), routes, AppLayout (wires features into the shell),
│   │                         # NavContent, ThemeMenu
│   └── providers/            # ThemeProvider (light | dark | system, persisted) + context
├── assets/brand/             # Miracle logos, copied from slates/brand/miracle (used as supplied)
├── styles/
│   ├── tokens.css            # brand palette + role tokens, light + dark: the source of truth for color
│   ├── index.css             # Tailwind import, @theme mapping tokens → utilities, markdown + code styles
│   └── animations.css        # shimmer, assistant-mark pulse, brand text, caret, reduced-motion overrides
├── components/               # app-agnostic; never imports from features/
│   ├── ui/                   # Icon, IconButton, Chip, Menu, MenuItem, Dialog, Skeleton, Spinner, Toaster, ...
│   ├── brand/                # MiracleLogo, AssistantMark (bot tile), BrandText
│   └── layout/               # AppShell, SideNav (rail ↔ drawer), TopBar, MobileDrawer, NavItem
├── features/
│   ├── chat/                 # ChatPage, components (Composer, ThinkingPanel, StepCard, AnswerMarkdown, ...),
│   │                         # hooks (useChatStream, useStickToBottom, useAutoGrow, useSpeechRecognition),
│   │                         # store.ts (zustand), reducer.ts (protocol event → message), types.ts
│   ├── history/              # Recent chats (GET/DELETE /agents/sessions)
│   ├── agents/               # AgentPicker + /explore gallery (GET /agents/agents)
│   └── feedback/             # thumbs up/down → POST /api/feedback
├── lib/                      # config, http, sse (fetch + ReadableStream parser), protocol types,
│                             # agentsClient, apiClient, userId, format
└── test/                     # Vitest: SSE parser, reducer/store, Composer placeholder, icon map
```

**Rules:**

- `features/*` may import `components/` and `lib/`. `components/` never imports `features/`; ESLint enforces this.
- One component per file.
- The wire types in `lib/protocol.ts` mirror `codebase/docs/api-contracts.md`. Change the contract doc first.

## How the chat stream works

1. `useChatStream.send()` adds the user message and an empty assistant message.
2. It POSTs to `/agents/chat/stream`.
3. `lib/sse.ts` parses the frames:
   - it handles chunk boundaries, CRLF and `: ping` comments;
   - it stops when the `AbortController` aborts (the Stop button).
4. Each event goes through `reduceAssistant()` in `features/chat/reducer.ts`:
   - `thought`s are kept only until the first `text`;
   - `step`s are upserted by `id`;
   - `card`s (structured tool results, shown verbatim) are kept on the message and drawn by
     `components/cards/CardRenderer`, which picks a component by `kind` (`exposure` → `ExposureCard`) and ignores
     unknown kinds;
   - `done` stores the usage, latency, model and the server `message_id`, which feedback needs.
5. If the stream ends with neither `done` nor `error`, the turn shows "Connection lost — retry".

## How to restyle

- **Colors:** edit `src/styles/tokens.css`. The raw palette is the `--brand-*` variables; components use the role
  tokens (`--ui-*`), each with a light value (`:root`) and a dark value (`.dark`). Utilities such as
  `bg-surface-container`, `text-on-surface`, `text-primary`, `bg-primary-hover` and `border-accent` pick up the change
  automatically. Contrast ratios for the main pairs are noted at the top of the file; keep text at 4.5:1 or more.
  `public/favicon.svg` hard-codes Dark Blue.
- **Shape:** `--radius-card` (10px), `--radius-control` (8px) and `--radius-chip` (6px) in `index.css` give
  `rounded-card`, `rounded-control` and `rounded-chip`. Structure comes from 1px `border-outline-variant` borders,
  not tinted surfaces.
- **Icons:** `components/ui/Icon.tsx` renders names from its static map (the app's icons plus common Material
  Symbols aliases) immediately; any other Lucide name is loaded on demand as its own small chunk, and unknown names
  show a bot icon. Use static names in app code: `src/test/icons.test.tsx` fails if one is missing from the map.
- **Type:** Poppins (400/500/600/700), self-hosted through `@fontsource/poppins` and imported in `main.tsx`;
  `--font-sans` and `--font-mono` (system monospace, for code only) are in `index.css`.
- **Motion:** the keyframes are in `animations.css`, and components use the emphasized easing `cubic-bezier(.2,0,0,1)`.
  `prefers-reduced-motion` switches off the CSS animations, and `MotionConfig reducedMotion="user"` does the same
  for `motion`.
- **Logo:** replace the files in `src/assets/brand/` and keep the names. Use `logo-miracle-dark` on light
  backgrounds and `logo-miracle-light` on dark backgrounds.

## How to add an agent to the picker

The picker, the nav's pinned agents, the suggestion chips and the Tools menu all come from `GET /agents/agents`.
**There is nothing to change in the frontend.**

1. Register the agent in the agents service, with its card: `id`, `name`, `description`, `icon` (any [Lucide](https://lucide.dev/icons)
   name such as `shopping_cart`, or a common Material Symbols name such as `support_agent`; unknown names show a bot
   icon), `model`, `starter_prompts` (4) and `tools`.
2. Restart the service. The new agent appears in the top-bar picker and in the `/explore` gallery.

To make it the default for first-time visitors, set `VITE_DEFAULT_AGENT=<id>`.

## Deploy

CI runs `npm ci && npm run build`, then uploads `dist/` to the frontend bucket:

```bash
gcloud storage rsync dist gs://<bucket> --recursive --delete-unmatched-destination-objects
```

- **Cache headers:** `index.html` is served with `Cache-Control: no-cache`; hashed assets get
  `public, max-age=31536000, immutable`.
- **Deep links** such as `/c/<id>`: the bucket's `not_found_page` is `index.html`, so a reload returns the app with
  a 404 status, which browsers render normally.
- The cleaner fix is a load-balancer URL-map rewrite, which is a planned action item.

## Known limits (baseline)

- No model selector. Documents (PNG, JPEG, PDF ≤ 10 MB) are attached with the paperclip in the `Composer`, uploaded
  to `POST /api/documents` and sent with the next turn as `document_ids` (BL-003).
- **Edit** puts the prompt back in the composer and sends it as a new turn; it does not rewrite history.
- **Regenerate** and **Retry** resend the prompt as a new turn. The server session keeps both turns, so reloading
  the chat shows both.
- Thoughts are not stored by the agents service, so a reloaded chat shows only the tool steps under "Show thinking".
