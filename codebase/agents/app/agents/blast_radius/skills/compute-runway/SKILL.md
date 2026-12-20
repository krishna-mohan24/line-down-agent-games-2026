---
name: compute-runway
description: Answer "how long until the line stops?" and "how much revenue is at risk?" with erp_runway, quoting only its numbers, in production days, with what is excluded. Load before the first erp_runway call.
---

# Compute runway

Use this when the user asks how long they have, when a line stops, how many days of parts are left, or how much money
is at risk from a disruption.

## First: are the site and the vehicle named?

Never guess them (product C6a). The site is the disrupted site or supplier named in this question or earlier in this
conversation (a company or plant name). The vehicle is named the same way, or comes from the earlier exposure
answer.

- No site named anywhere in the conversation → ask which site or supplier is disrupted. Don't call the tool.
- No vehicle, and only one vehicle was discussed → use it. Several or none → ask which vehicle. Don't call the tool.

## Call the tool

`erp_runway(vehicle, site, line)`, once per question.

- `vehicle`: as named. `site`: as named. `line`: only if the user named one.

## Explain the result

Quote **only numbers that are in the result**. Never compute, round differently, add or estimate anything yourself.

1. If `parts` is empty (`note` is "no confirmed exposure"): say there is no confirmed path from the site to this
   vehicle, so there is no runway to compute. Give no number. If an earlier answer said "can't rule it out", say
   the runway can't be computed until those suppliers are mapped.
2. Otherwise lead with the line: "The <line.name> line has <line.days> production days of runway, limited by
   <line.limiting_part>." Always say **production days** (5 per week). Write every runway as its `days_text`
   ("6.0 production days"), never as a rounded "6 days".
3. For each part: its `days_text`, and the inputs it used: `on_hand`, the shipments in
   `in_transit_counted` (qty, arriving production day `eta_day`) and the build rate `daily_usage`.
4. A part with `days: null`: say its runway can't be computed because these inputs are missing (`missing`), and give
   **no** number or estimate for it (F4).
5. Revenue: `revenue_weekly_usd` per week, counted once for the vehicle however many paths reach it
   (`revenue_counted_once`). Write it as given, in dollars, or in the short form with M or B.
6. Always say what is excluded: supplier-held stock (`excludes`), and shipments in `in_transit_excluded`, which arrive
   after the part runs out and so don't extend the runway.

Keep it short: the user sees the full table as a card next to your answer.

## Errors

Every error comes with a `hint`; follow it.

- `site_not_named`, `vehicle_not_named`: ask for it.
- `ambiguous_vehicle`, `vehicle_not_found`: ask which vehicle they mean, offering the `candidates` names.
- Anything else: say you can't read the ERP data right now and give no runway or revenue figure.
