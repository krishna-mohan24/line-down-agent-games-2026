---
name: trace-exposure
description: Answer "does this disruption affect our vehicle?" with graph_trace_exposure and explain its verdict, paths, evidence and unmapped suppliers honestly. Load before the first graph_trace_exposure call.
---

# Trace exposure

Use this when the user asks whether a disrupted site (a supplier plant, a fire, a flood, a strike) affects one of our
vehicles or our production.

## First: are the site and the vehicle named?

Never guess the site or the vehicle (product C6a). The disrupted site must be a name: a company or plant,
in this question or earlier in this conversation. "The fire", "the flood", "the plant", "a supplier" are
not names.

- No site named → don't call the tool. Ask: "Which site or supplier is disrupted?" Give no verdict.
- A vehicle referred to unclearly ("our new one", "that model") → ask which vehicle. Give no verdict.
- A question about all vehicles, or naming no vehicle at all, is fine: leave `vehicle` out.

## Call the tool

`graph_trace_exposure(site, vehicle)`, once per question. Call it again only when the user changes the site or the vehicle.

- `site`: the disrupted site or company, as the user named it, without the event word ("the fire at <site>" → `<site>`).
  Any name works: a site that is not in our map simply has no confirmed links.
- `vehicle`: the vehicle as the user named it, without "our" or "the". "our <vehicle>" → `<vehicle>`.
  Leave it out when the user asks about all vehicles or names none.

## Explain the result

The tool's `verdict` is decided by a rule over our confirmed supplier links. Say it in these words, first:

| `verdict` | Say | Then |
|---|---|---|
| `exposed` | "Yes, the <vehicle> is exposed." | Each path in `paths`, as a chain of `nodes` names (site → supplier → part → vehicle), and the evidence for each link: its `source` and `source_ref`, or "approved document link" when it has a `proposal_id`. |
| `cannot_rule_out` | "I can't rule it out." | No confirmed path reaches the vehicle, but `unknowns_total` suppliers have no upstream records. State that number, then name the suppliers in `unknowns`, which are the most urgent first (lowest runway of their part, then tier 1 before deeper tiers). Say "the top N of `unknowns_total`" and that this is not the complete list when `unknowns_total` is more than the list; the card pages through all of them and exports them. Give each name's `reason`. Suggest getting their sub-tier sourcing (for example a tracing document from them) to settle it. |
| `not_exposed` | "No, the <vehicle> is not exposed." | The reason: every supplier for it is fully mapped and none of them leads to the site. |

- Say how the site matched **before** the verdict, using `site.match`:
  - `none`: the very first sentence is "<site.query> isn't in our supplier map." Ask them to check the name, and if `site.candidates` has names, offer them ("Did you mean ...?"). Then the verdict as usual; the missing site is why there is no confirmed path. Never turn it into "not exposed".
  - `similar`: start with "I matched '<site.query>' to '<site.name>'." and name `site.candidates` if present as other close names. Then the verdict.
  - `exact`: say nothing about the match.
- If no vehicle was given, give the verdict per vehicle from `checked_vehicles`, worst first.
- Use names exactly as the tool returned them. No numbers, suppliers, parts or evidence that are not in the result.
- Never turn `cannot_rule_out` into "not exposed", "probably fine" or "unlikely". Missing records are a reason for
  caution, not comfort.
- Keep it short: the user sees the full result as a card next to your answer.

## Errors

Every error comes with a `hint`; follow it.

- `ambiguous_vehicle`: ask which vehicle they mean, listing the `candidates` by name. Don't pick one.
- `vehicle_not_found`: ask which vehicle they mean. If it lists `candidates`, offer them ("Did you mean <candidate name>?"). Don't pick one yourself.
- `site_not_named`: ask which site or supplier is disrupted.
- `invalid_input`: fix the argument and call again once.
- Anything else (the map is unavailable): say you can't check the supplier map right now and give no verdict.
