# Demo runbook (BL-008)

The 1:30, three-moment demo on the deployed dev app. Every company and figure is fictional sample data. This file
holds no URL, password or client value: pass them in at run time.

## Before you present

1. **Ten minutes before:** warm both services (min 0 instances, ADR 016).
   `python scripts/demo_prep.py warm --backend <backend-url> --agents <agents-url>`
2. **Five minutes before:** reset and check the starting state. The password comes from the environment.
   `APP_PASSWORD=<password> python scripts/demo_prep.py reset --backend <backend-url> --site "<demo site, from the pack>"`
   `reset` prints `ready` only when the verdict is "cannot rule it out", no path is confirmed, and at least one
   supplier shows "no upstream records". Anything else: do not present live.
3. **One minute before:** `warm` again, open the app, sign in, open a new chat, keep the file picker on the sample
   folder. Have the recording open in another tab.

If `warm` or `check` fails twice, present from the recording.

## The three moments (target 1:30 in total)

The exact prompts, the demo site name and the document files are client data, so they are not in this repo. They
are in the client pack's `demo/demo-script.md` (outside the repo, ADR 018).

| # | What you do | Shows |
|---|---|---|
| 1 (~20 s) | Ask whether the disruption affects the pickup. The answer: no confirmed link, but two suppliers have no upstream records. | Knowledge graph, honest "can't rule it out" |
| 2 (~40 s) | Upload the handwritten document, ask the assistant to propose the links it shows, approve. Upload the typed sub-tier declaration the same way. Open **AI Activity**: the handwritten page goes to the strong model, with the reason and cost. | Multimodal, model routing, human approval |
| 3 (~30 s) | Ask again: two paths, the days left (inputs shown), revenue counted once. Ask what suppliers owe, then for the draft notice: it waits for approval, nothing is sent. | Tools and skills, trust |

The prompts are the ones the evals use (cases g01, g05, g12), so their behavior is measured.

## If handwriting fails live

Upload the typed copy of the same note (in the pack's `demo/` folder; same words and links, fast model, so say
that on the AI Activity panel), then carry on. Switch to the recording if anything stalls for more than 10 s
(JUDGING rule 9).

## After a run

Run `reset` again (step 2) so the next run starts at "can't rule it out".

## Known gaps to know before you present

- The typed copy matches the handwritten note by construction, but I have not run it through the agent to confirm
  it proposes the same links. Run it once before relying on it.
- The handwritten file is font-rendered, not a real scan. Measured reading of a real page is not known. Replace it
  with a real scan of the same content before rehearsing.
- The clarification question comes from a different eval sample (an unclear part number), not from these
  documents. Decide whether the demo adds that upload; it adds time.
- First text on a document turn measured 5 to 12 s against the 5 s target (local runs), so moment 2 may take
  longer than 40 s. Time it on the deployed URL.
- The cheap model sometimes reads the handwritten page as "typed" (about a third of runs), so the AI Activity
  panel then shows the mid-tier model instead of the strong one.
