---
status: accepted
date: 2026-12-17
area: 10. UI architecture
serves: s01–s06, §12 demo, Agentic UX
---

# 010. Ui cards and activity panel

## Context
Keep the React + Vite chat UI (given). The demo glances at AI Activity mid-flow (moment 2) without leaving the chat.

## Options
### 1. Card renderers in the message list + collapsible AI Activity side panel
- Good: Everything visible on one screen on stage
- Bad: A narrower chat column when the panel is open

### 2. Separate /activity page
- Good: Cleaner layout
- Bad: Tab switch during the demo

### 3. Cost on step cards only
- Good: Least UI
- Bad: No totals, so no savings number

## Decision
Chosen: **Card renderers + AI Activity side panel**, decided by the user on 2026-12-17. Same as the Architect's recommendation.

## Consequences
- Components: `ExposureCard`, `RunwayCard`, `LinkProposalsCard` (page image with evidence box, approve/reject, clarification chips), `ObligationsCard`, `NoticeDraftCard`, `ActivityPanel`, attach button in `Composer`.
- No generated UI (not an assigned area): fixed components keyed by card kind.
- Tasks: t05, t09, t13, t17, t21, t25
