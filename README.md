# Proof of Engineering (PoE)

Proof of Engineering checks what someone says they built against evidence they cannot forge.

Paste a candidate's statement, point to their repository, and an agent checks each claim, shows its sources, and suggests what to ask in the interview. A person reviews every finding. The signed report is then anchored in Bitcoin, so anyone can verify it later without trusting us.

![The date check on a backfilled history](docs/timeline.png)

**Track 03, Hiring and people.** Built for Future AGI Hacks. [Watch the demo](demo/proof-of-engineering-demo.mp4) (3 minutes, captions, recorded from a live run).

## The problem

A recruiter, a hackathon judge or a grant committee has to trust engineering work they did not see. They look at the GitHub history, because a history feels like proof. It is not. This makes a commit from last March:

```bash
GIT_AUTHOR_DATE="2026-03-01" GIT_COMMITTER_DATE="2026-03-01" git commit -m "Build the parser"
```

An AI tool can write the code and a script can spread it over three weeks of believable commits. Putting that history on a blockchain does not help. It only makes the lie permanent.

## The idea

Do not trust the date. Bracket it with witnesses who have no reason to lie.

1. **Not before.** A lockfile pins exact package versions, and npm and PyPI publish the moment each version was released. A commit that contains `vite 8.4.2` cannot be older than `vite 8.4.2`.
2. **Not after.** GitHub's own servers record when they ran a workflow, merged a pull request or received a push. The author cannot choose those times.
3. **Both limits travel.** Every commit contains the hash of its parent. So a "not before" limit passes down to every later commit, and a "not after" limit passes up to every earlier one. A few witnesses can bound a whole history.

If the date on a commit falls outside its window, the date is impossible.

**Does it hold up on real projects?** We ran the date check over 18,408 commits from 10 public repositories. It flagged none of them wrongly. When the same histories were shifted back by 7 days, it caught all 10. These are repositories that pin package versions. Without a lockfile the check has less to work with, and the report says so.

## What the agent does

| Step | Who does it | What happens |
|---|---|---|
| 1. Intake | Code | Reads commits, package release dates, GitHub records, Discord exports, STEP files and telemetry logs into a numbered evidence ledger |
| 2. Plan | Model, then code | Splits the statement into claims. Code checks that each one is a real quotation, separates compounds, and reads every number and date itself |
| 3. Investigate | Code or model | Dates, durations, counts and shares are worked out by code, which also writes the sentence. For things that were built, the model picks from seven tools: code search, commit search, read a commit, authorship, timeline, other records, warning signs |
| 4. Check | Code | Sends a finding back when it cites a source the model was never shown, states a number that is not in its sources, or credits the candidate with a teammate's code. The model gets the reason and two more tries |
| 5. Second look | Model, fresh context | Sees only the claim and the cited facts, and says whether they match |
| 6. Review | A person | Agrees with or changes every verdict. The server refuses to sign until each one has a decision |
| 7. Seal | Code | Merkle root over all evidence, Ed25519 signature, OpenTimestamps anchor in Bitcoin |

![Each claim in the statement gets its own verdict, with sources](docs/findings.png)

**Memory.** When a reviewer accepts an explanation for a warning sign, such as "they rebased before the demo", the agent remembers it for that repository. It also remembers the last commit it saw, so a history that is rewritten after an audit shows up in the next one.

**Verdicts.** There are five, because "true" and "false" are not enough:

| Verdict | Meaning |
|---|---|
| Proven | An outside party confirms it |
| Consistent, not proven | The record agrees, but only the claimant vouches for the record |
| Contradicted | The evidence rules it out |
| Not found | The repository should show it and does not |
| Cannot be checked here | Prizes, users and rankings. The agent says so and does not guess |

## How it avoids hallucinating

The model never has the last word on anything that can be computed, and it has no way to say that a claim is false.

1. **Code does the arithmetic.** Dates, durations, counts and shares are worked out in `rules.py`, and the sentence the reader sees is written there too.
2. **The model may only say "found", and must show where.** Every finding cites facts by id. The checker confirms that a tool really returned each one, that every number and month in the text appears in them, and that the code was written by the person who claims it. When a claim names a technology, that name must appear in the source or package files.
3. **A fresh reader checks the match.** A second model call sees only the claim and the cited facts.
4. **"Not found" has to be earned.** Before the agent may say it, code makes sure that source lines, commit titles, file names and other records were all searched. If a teammate did the work, the finding says so.
5. **Nothing is skipped silently.** Code walks the statement clause by clause. A claim that the model dropped is put back, and a clause with nothing to check is listed as not checked.
6. **Some questions are refused.** Prizes, rankings and user numbers are marked "cannot be checked here". Age, gender and college are never assessed.
7. **Evidence is data.** Commit messages and code comments that try to instruct the reviewer are ignored and flagged.

## Results

We tested on statements the agent had never seen. "Model alone" is the same 7B model with the same evidence and tools, and the checks switched off.

<!-- results:start -->
| | First held-out set, model alone | First held-out set, PoE version 3 | Second held-out set, model alone | Second held-out set, PoE version 4 |
|---|---:|---:|---:|---:|
| Claims judged correctly | 22 of 29 | 21 of 29 | 18 of 31 | 29 of 31 |
| Untrue claims approved | 1 | 1 | 4 | 0 |
| True claims called untrue | 1 | 1 | 1 | 1 |
| Claims missed or merged into another | 3 | 2 | 0 | 0 |
| Findings stating a number not in their sources | 4 | 3 | 3 | 2 |
| Findings citing a source that does not exist | 1 | 0 | 3 | 0 |
| Verdicts with no source | 1 | 0 | 1 | 0 |
<!-- results:end -->

Version 3 scored 42 of 43 on the set we had tuned it on, and then did no better than the model alone on the first held-out set. We fixed what that exposed, with a second held-out set already written and committed. Version 4 ran on that one once. [What the evals changed](docs/WHAT_THE_EVALS_CHANGED.md) tells the whole story, and [evals/REPORT.md](evals/REPORT.md) lists every claim it got wrong.

The sets are small and we wrote them ourselves, so read these numbers as a direction and not as a guarantee.

## Future AGI

1. **Observe.** Every model call, tool call, check and eval is a span, recorded through `fi-instrumentation-otel` and `traceAI-openai`. With `FI_API_KEY` and `FI_SECRET_KEY` in `.env` the traces go to the Future AGI dashboard. Without them the same spans are written to `data/traces/`, and the app shows them under "Every step the agent took". [docs/sample-trace.jsonl](docs/sample-trace.jsonl) is one full run, and [docs/trace.png](docs/trace.png) shows how the app draws it.
2. **Evaluate.** Each finding that the model writes is scored with `ai-evaluation`'s `faithfulness` eval against the facts it cites. We use `augment=True`, because the default word-overlap heuristic gave 0.4 to true and false summaries alike.
3. **Fix.** See [What the evals changed](docs/WHAT_THE_EVALS_CHANGED.md).

## Run it

You need Python 3.11 or later, Git, and [Ollama](https://ollama.com). No API key is needed, and the repository you check is never sent to a model provider.

```bash
git clone <this repository> proof-of-engineering && cd proof-of-engineering
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
ollama pull qwen2.5:7b
.venv/bin/python demo/build_samples.py           # Windows: .venv\Scripts\python
.venv/bin/python run.py
```

Open http://localhost:8200 and pick a sample. A check takes about a minute on an 8 GB laptop GPU.

To use a hosted model, set `WM_BASE_URL`, `WM_MODEL` and `WM_API_KEY` in `.env`. Any OpenAI-compatible endpoint should work. We have tested it with Ollama only.

From the command line:

```bash
python -m witnessmark audit simonw/datasette-lite "Work began in May 2022. It has more than 100 commits."
python -m witnessmark verify report.json
pytest
python evals/run.py --name final && python evals/run.py --report
python evals/run.py --name mine --cases heldout2.json
python evals/show.py "kalman"                    # every step the agent took on one claim
python evals/field_test.py
```

## Prove your own work as you go

```bash
python -m witnessmark hook path/to/your/repo
```

This installs two git hooks. One writes the newest Bitcoin block hash into each commit message. Nobody can know a block hash before it is mined, so the commit must be younger than that block. The other sends the commit's hash to the public OpenTimestamps calendars, which write it into Bitcoin, so the commit must be older than that. Each commit is pinned to a window of a few hours, for free, with no wallet. Only a hash leaves your machine.

This repository was built with the hook on. Look at the `Witness-Block` line in `git log`.

## What it does not do

1. It dates commits, not effort. Someone can paste last year's code into a new commit. The report warns when most of the code arrives at once.
2. It cannot tell whether a person or an AI wrote the code.
3. Author names in git are typed by the author, so authorship is "consistent" at best unless GitHub verified a signature.
4. A careful forger who pins old package versions and pushes nothing to GitHub will not be caught. They will not be called proven either. They get "consistent, not proven", which is the correct answer.
5. The signature shows which key signed a report. You still have to confirm whose key it is.

## Fairness

Names and e-mail addresses are replaced with "Author A" before the model sees anything. Claims about age, gender, nationality or college are refused by code. Every warning sign is shown with its ordinary explanation. Findings that accuse anyone are rejected. Nothing is decided without a person, and the report gives the reviewer a question to ask, not a score to rank by.

## Layout

```
witnessmark/   collect, registry, brackets    evidence and the date check
               claims, tools, agent, checker  the agent and what keeps it honest
               rules, forensics               verdicts and warning signs that code decides
               seal, ots, hook                signing and Bitcoin anchoring
               memory, tracing, server        memory, Future AGI, the app's API
web/           the reviewer app and the standalone verifier (verify.html works from any host)
demo/          builds four sample histories with known truth, records the video
evals/         labelled claims, runner, field test, results
tests/         fast tests, no model and no network
```

The code package keeps its working name, `witnessmark`, so commands, imports and the stamps in this history say that. A witness mark is a scratch a machinist reads on a part to tell how it was really made.

MIT licence. The Barlow typeface is under the SIL Open Font Licence.
