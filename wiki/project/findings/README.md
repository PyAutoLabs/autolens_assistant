# wiki/project/findings/

One file per **finding**: a dated, one-sentence claim the results support, the fits and
figures behind it, and what it changed. The results site
(`python -m autofit.export site --findings wiki/project/findings`) shows them as a
timeline, newest first, each opening onto its evidence.

Findings are short on purpose. The journal (`wiki/project/YYYY-MM-DD-*.md`) records what
was done; a finding records what was *learned*, in one sentence a collaborator can read
without the journal.

## A finding file

`YYYY-MM-DD-<short-slug>.md`, copied from
[`../_finding_template.md`](../_finding_template.md):

| Field | Required | What it holds |
|---|---|---|
| `date` | yes | When the finding was reached (ISO date). |
| `claim` | yes | One sentence. |
| `status` | yes | `draft`, `confirmed` or `retracted`. |
| `drafted_by` | yes | `agent` or `human`. |
| `confirmed` | when confirmed | The date the human confirmed it. |
| `evidence` | no | A list of `result: <identifier>`, `stage: <search name>` or `figure: <PNG path inside the project>`. |
| `changed` | no | One sentence on what it changed. |

The body is a few short paragraphs at most. The site shows a file it cannot read under
"Findings not shown", with the reason, and never as a finding.

## Who writes what

- **An agent may draft a finding** (`status: draft`, `drafted_by: agent`) when a session
  produces a result worth keeping. The site marks it "agent draft — not confirmed".
- **Only the human confirms one.** Confirming means the human says, in their own words,
  that the claim stands. Then, and only then, set `status: confirmed` and `confirmed:
  <date>`, keep the claim as the human worded it, and write the Cortex entry:

  ```bash
  python3 scripts/cortex.py log <project> "<claim> (finding: wiki/project/findings/<file>)" --kind result
  ```

  run from the PyAutoCortex checkout. This is the Cortex rule "never write a result the
  human did not say": the ledger gets a `result` only from a confirmed finding.
- **A finding that turns out wrong is retracted, not deleted**: set `status: retracted`
  and add a line to the body saying why. The timeline shows it struck through, so the
  history of what was believed stays visible.

## The automatic entries

Each site build that sees new or changed results also adds one dated, factual line to the
timeline (for example "3 new or changed: source_pix[2] 2 completed, 1 failed (oom)").
Those lines are written by the build, need no author, and are never findings.
