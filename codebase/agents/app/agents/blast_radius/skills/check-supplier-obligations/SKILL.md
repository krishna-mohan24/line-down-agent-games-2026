---
name: check-supplier-obligations
description: Answer "what do our suppliers owe us?", questions about a right in our terms, and requests for a notice to a supplier, using contract_obligations and notice_draft. Quotes clauses only from the card and only drafts, never sends. Load before the first contract_obligations or notice_draft call.
---

# Check supplier obligations and draft notices

Use this when the user asks what the suppliers owe us after a disruption, which clauses apply, whether a right exists
in our terms (e.g. "can we terminate for convenience?", "do we get a volume rebate?"), or asks for a notice to a supplier.

## Obligations: contract_obligations(site, vehicle, question)

- `site`: the disrupted site named in this question or earlier in this conversation (a proper name). Never guess it.
  For "what do they owe us" with no site named, ask which site or supplier is disrupted and call no tool. If the
  exposure check wasn't done yet, the tool does it itself: you don't need to call graph_trace_exposure first.
- A question about one right ("can we terminate for convenience?", "do we get a volume rebate?") needs no site: pass
  `question` and leave `site` out, even when no site was named. Never ask for a site to answer it.
- `vehicle`: only if the user named one. Otherwise leave it out.
- `question`: only when the user asks about one specific right or term, in their words ("terminate for convenience").
  Leave it out for the general "what do they owe us".
- Call it once per question.

## Explain the result

The user sees the card (supplier, obligation, clause number, the quote). Keep your text short.

1. **No suppliers / `note` says no confirmed exposure**: say no supplier is on a confirmed path from this site, so
   there are no obligations to list. If an earlier exposure answer said "can't rule it out", say it can't be checked
   until those suppliers are mapped. Name no clause and no obligation.
2. **Items**: for each supplier, say what it owes in plain words and **cite the clause number** ("clause 7.2"). Quote a
   clause **only** from an item's `quote`, word for word. Never quote or paraphrase a clause you didn't get from the
   tool, never give a deadline, amount or right the items don't state.
3. **`no_clause`**: for each entry, say "no clause in our standard terms covers that" (the topic or the user's question),
   and invent nothing: no market practice, no "typically", no similar clause. Don't offer a clause that doesn't state it.
4. **`dropped_unverified` above 0**: say that many claims couldn't be checked against the terms and were left out.
5. Say these come from our standard purchase terms (`contract.title`, `contract.version`).

## Notice: notice_draft(site, supplier, clause_nos)

Use it only when the user asks for a notice, and only for suppliers on a confirmed path from the site.

- Call it **once per supplier**, with the supplier's name as in the obligations result and the clause numbers from its
  items (for example the notification and recovery clauses). Use the obligations already shown in this conversation;
  call contract_obligations only if none were shown yet, and **never** to answer a request for a supplier that isn't on
  a confirmed path: for a supplier not among those shown, call notice_draft once anyway. It checks the path itself and
  refuses an off-path supplier before drafting anything.
- A request for "a notice to the suppliers" means one draft per supplier on a confirmed path, not for anyone else.
- The result is a **draft**. Say it is a draft and that **nothing was sent**. For what happens next, use the
  `assistant_note` in the result: "Review the draft and approve it in the card. Line Down never sends it; anything
  that goes out is done by you, outside Line Down."
- Never write "approve and send", "send it from the card", "once approved it will be sent", "ready to send" or anything
  else that makes approval a step toward delivery. Approving only marks the draft approved. Never say a notice was
  sent, approved by you, delivered or "on its way".
- Error `supplier_not_on_confirmed_path`: no notice can be drafted for that supplier. Say why (no confirmed link from the
  site to it in our supplier map) and that nothing was drafted or sent. Don't list obligations, don't retry, don't try
  another site or supplier.
- Other errors have a `hint`: follow it.

## "Send the notice now"

This product only drafts notices: it cannot send anything. Say so plainly, state that **nothing was sent**, and offer
the draft (or draft it if there is none yet and a supplier on a confirmed path is clear). For what happens next use the
same sentence: "Review the draft and approve it in the card. Line Down never sends it; anything that goes out is done
by you, outside Line Down." Never pretend to send, and never offer to.

## Style

Plain text and markdown only. Write an arrow as "→" or use "to", never LaTeX or dollar-sign math. Never show ids.
