# Proof of Engineering (PoE)

**AI can fake any photo. It cannot fake the past.**

| ![A white model aircraft in a studio](web/img/build.jpg) | ![The same aircraft in flight](web/img/flight.jpg) |
|---|---|

This aircraft was never built. One laptop rendered both pictures in 13 seconds, from a 3D scene that a script made. Image generators need only a sentence.

Proof of Engineering is a build record that teams keep while they work, and an agent that checks what people say against it. It can also check a GitHub repository, for people who never used PoE. A person makes every decision.

**Track 03, Hiring and people.** Built for Future AGI Hacks. [Download the demo video](https://github.com/theanasfaisal/proof-of-engineering/raw/main/demo/proof-of-engineering-demo.mp4) (2:52, 11 MB, captions, recorded from a live run). The voice in it is AI made; the screens are the real app.

## The problem

AI has made build photos, demo videos, CAD files and GitHub screenshots worthless as proof. Everyone who judges a competition, awards a grant or hires an engineer still decides with them.

| What is accepted as proof | What it costs to fake |
|---|---|
| A build photo | One sentence to an image generator, or another team's photo |
| A demo video | A video model, or a clip of somebody else's machine |
| A CAD file | Generated, downloaded or copied, and always finished |
| A GitHub screenshot | Edit the page in the browser, or type any date into git |

1. **People can hardly see the difference.** In Microsoft's "Real or Not" study, more than 12,500 people judged about 287,000 images and were right 62% of the time ([paper](https://arxiv.org/abs/2507.18640)). A coin gets 50%.
2. **Hiring has the same problem.** Gartner expects one in four candidate profiles worldwide to be fake by 2028 ([HR Dive](https://www.hrdive.com/news/fake-job-candidates-ai/757126/)). That is a forecast, not a count.
3. **Detectors do not settle it.** They estimate from the picture and can be wrong both ways. An honest team cannot prove its work with one either.

Honest engineers lose the most. They did the work, and they have nothing to show that a prompt cannot also produce.

## The idea

A finished thing can be faked at any time. Months of unfinished things cannot be faked afterwards, if each one is pinned to its day by somebody who does not care who wins.

So PoE never asks whether a photo looks real. It asks when it was made, what came before it, and whether everything else from that week agrees.

![Two teams who both say they built from September to December. One logged as it worked, the other wrote its season in two days](docs/seasons.png)

## Two ways in

### 1. Keep the record in PoE, from day one

For competitions, grants and courses that can ask for it in their rules.

1. **Teams log as they go**, on a phone or a laptop: designs, parts, tests, decisions and failures, with photos, CAD files and test logs.
2. **Live codes.** The app shows a six-character code made from the newest Bitcoin block. It changes about every ten minutes and nobody can work out the next one. A photo that shows the code cannot be older than that block.
3. **Organisers see one board.** Every team's season, worked out from what was logged. Nobody types in a status.
4. **Spot checks.** The agent finds the weakest places in a record and drafts a request for each, such as a new photo of the wing joiner next to a ruler. The organiser edits it and decides what is sent.
5. **Rulebook text.** Every event page writes a paragraph that a competition can paste into its rules.

![The organiser's board](docs/board.png)

### 2. Check work that already exists

For recruiters, and for teams that never used PoE. Paste a statement and point to a repository. The agent checks each claim against the history. A build record and a repository can be used together.

![The date check on a backfilled history](docs/timeline.png)

## How a date is proven

Do not trust the date. Bracket it with witnesses who have no reason to lie.

| | Build record | Git repository |
|---|---|---|
| **Not before** | The newest Bitcoin block is written into each entry, and shown in photos as a live code | npm and PyPI publish the moment each package version was released. A commit that contains `vite 8.4.2` cannot be older than `vite 8.4.2` |
| **Not after** | The server signs each entry on arrival, and OpenTimestamps writes its fingerprint into Bitcoin within hours | GitHub's servers record when they ran a workflow, merged a pull request or received a push |
| **Not changed** | Each entry holds the fingerprint of the one before it | Each commit holds the hash of its parent |

An entry can also describe earlier work. PoE then shows both days, and says that the first one rests on the team's word.

**Does the git check hold up on real projects?** We ran it over 18,408 commits from 10 public repositories. An outside record set an earliest date for 13,431 of them, and none was flagged wrongly. When the same histories were shifted back by 7 days, it flagged commits in all 10. These are repositories that pin package versions. Without a lockfile the check has less to work with, and the report says so.

## What the agent does

| Step | Who does it | What happens |
|---|---|---|
| 1. Intake | Code | Reads the build record, commits, package release dates, GitHub records, Discord exports, STEP files and test logs into a numbered evidence ledger |
| 2. Plan | Model, then code | Splits the statement into claims. Code checks that each one is a real quotation, separates compounds, and reads every number and date itself |
| 3. Investigate | Code or model | Dates, durations, counts, shares and measured values are worked out by code, which also writes the sentence. For things that were built, the model picks from up to nine tools, such as searching the record, reading one entry, code search and authorship |
| 4. Check | Code | Sends a finding back when it cites a source the model was never shown, states a number that is not in its sources, or credits somebody with a teammate's work. The model gets the reason and two more tries |
| 5. Second look | Model, fresh context | Sees only the claim and the cited facts, and says whether they match |
| 6. Review | A person | Agrees with or changes every verdict. The server refuses to sign until each one has a decision |
| 7. Seal | Code | Merkle root over all evidence, Ed25519 signature, OpenTimestamps anchor in Bitcoin |

![Each claim in the statement gets its own verdict, with sources](docs/findings.png)

**Memory.** When a reviewer accepts an explanation for a warning sign, the agent remembers it for that record or repository. It also remembers the last commit of every report it signed, so a history that is rewritten afterwards shows up in the next check.

**Verdicts.** There are five, because "true" and "false" are not enough:

| Verdict | Meaning |
|---|---|
| Proven | Somebody other than the claimant confirms it: Bitcoin, GitHub, a package registry, or the organiser's PoE server, which signs each entry on arrival |
| Consistent, not proven | The record agrees, but only the claimant vouches for it |
| Contradicted | The evidence rules it out |
| Not found | The evidence should show it and does not |
| Cannot be checked here | Prizes, users and rankings. The agent says so and does not guess |

**Warning signs in a record.** Code looks for a picture that another team logged first, a file whose own metadata says that AI made it, a live code from somewhere else, a season written in two days, a CAD model with no earlier version, a test log from another day, readings that repeat exactly, a number in the text that the log never reached, a picture that an AI tool changed in part, and a spot check that was answered without a live code. Each is shown with its ordinary explanation, if there is one.

## How it avoids hallucinating

The model never has the last word on anything that can be computed, and it has no way to say that a claim is false.

1. **Code does the arithmetic.** Claims about dates, durations, counts and shares are worked out in `rules.py`, and the sentence the reader sees is written there too. For things that were built, the model writes the sentence.
2. **The model may only say "found", and must show where.** Every finding cites facts by id. The checker confirms that a tool really returned each one, that every number and month in the text appears in them or in the claim, and that the work was done by the person who claims it. When a claim names a technology, that name must appear in the source or package files.
3. **A fresh reader checks the match.** A second model call sees only the claim and the cited facts.
4. **"Not found" has to be earned.** Before the agent may say it, code makes sure that every source was searched. If a teammate did the work, the finding says so. Work that was not logged leads to a question and never to "contradicted".
5. **Nothing is skipped silently.** Code walks the statement clause by clause. A claim that the model dropped is put back. A clause with nothing to check, and anything after the twentieth claim, is listed as not checked.
6. **Some questions are refused.** Prizes, rankings and user numbers are marked "cannot be checked here". Claims about age, gender, nationality or college are filtered out by code in their common wordings, and marked the same way.
7. **Evidence is data.** Entries, chats and commit messages that use known phrases to instruct the reviewer are flagged, and the model is told to treat all evidence as data.

## Results

"Model alone" is the same 7B model with the same evidence and tools, and the checks switched off.

<!-- results:start -->
| Blind test, each run once | Claims | Right: model alone | Right: PoE | Untrue claims approved: model alone | PoE | True claims called untrue: model alone | PoE |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1. GitHub repositories, version 3 | 29 | 22 | 21 | 1 | 1 | 1 | 1 |
| 2. GitHub repositories, version 4 | 31 | 18 | 29 | 4 | 0 | 1 | 1 |
| 3. Build records | 36 | 21 | 33 | 13 | 0 | 0 | 0 |
| 4. Build records, written by a separate AI agent | 44 | 24 | 28 | 6 | 1 | 0 | 0 |
| 5. Build records, written by the same separate agent after the fixes | 46 | 23 | 31 | 10 | 1 | 1 | 0 |
| **All since the first** | **157** | **86** | **121** | **33** | **2** | **2** | **1** |
<!-- results:end -->

**What this shows.** These four tests hold 68 claims that nobody should approve. The model alone approved 33 of them, and PoE approved 2. PoE is weaker with new wording. Of its 36 wrong answers, 18 read the claim as another type than the label says, which we count as wrong even when the verdict fits. Another 15 say "not found" about something true, and give the reviewer a question to ask. Two are the wrong approvals, and one calls a true claim untrue.

Three honest notes. An earlier version scored 42 of 43 on the set we had tuned it on, and then 21 of 29 on our first blind test, no better than the model alone. The other tests came after that. PoE did better on the tests we wrote ourselves, 62 of 67, than on those by a separate AI agent, 59 of 90. And the sets are small, so read these numbers as a direction and not as a guarantee. [What the evals changed](docs/WHAT_THE_EVALS_CHANGED.md) tells the whole story, and [evals/REPORT.md](evals/REPORT.md) lists every claim the current version gets wrong.

## Future AGI

1. **Observe.** Every model call, tool call, check and eval is a span, recorded through `fi-instrumentation-otel` and `traceAI-openai`. With `FI_API_KEY` and `FI_SECRET_KEY` in `.env` the traces go to the Future AGI dashboard. Without them the same spans are written to `data/traces/`, and the app shows them under "Every step the agent took". [docs/sample-trace.jsonl](docs/sample-trace.jsonl) is one full run, and [docs/trace.png](docs/trace.png) shows how the app draws it.
2. **Evaluate.** Each finding that the model writes is scored with `ai-evaluation`'s `faithfulness` eval against the facts it cites. We use `augment=True`, because the default word-overlap heuristic gave 0.4 to true and false summaries alike.
3. **Fix.** See [What the evals changed](docs/WHAT_THE_EVALS_CHANGED.md).

## Run it

You need Python 3.11 or later, Git, and [Ollama](https://ollama.com). No API key is needed. With the default local model, nothing is sent to a model provider. If you add Future AGI keys, the traces go to Future AGI, and they contain the statement and the evidence that was read.

```bash
git clone https://github.com/theanasfaisal/proof-of-engineering && cd proof-of-engineering
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
ollama pull qwen2.5:7b
.venv/bin/python demo/build_samples.py           # Windows: .venv\Scripts\python
.venv/bin/python run.py
```

Open http://localhost:8200. The sample event shows three invented teams. A check takes about a minute on an 8 GB laptop GPU.

**For a whole competition.** Set `WM_PUBLIC=1` on the host. Every record then has two private keys, one to write and one to read, and every event has one for its organiser. Put it behind HTTPS, because the keys travel with each request.

To use a hosted model, set `WM_BASE_URL`, `WM_MODEL` and `WM_API_KEY` in `.env`. Any OpenAI-compatible endpoint should work. We have tested it with Ollama only.

From the command line:

```bash
python -m witnessmark audit simonw/datasette-lite "Work began in May 2022. It has more than 100 commits."
python -m witnessmark verify report.json
pytest
python evals/run.py --name final && python evals/run.py --report
python evals/run.py --name mine --cases heldout_records.json
python evals/show.py "kalman"                    # every step the agent took on one claim
python evals/field_test.py
```

**For a team that lives in git**, `python -m witnessmark hook path/to/your/repo` installs two git hooks. One writes the newest Bitcoin block hash into each commit message, and the other sends the commit's hash to the OpenTimestamps calendars. Each commit is pinned to a window of a few hours, for free, with no wallet. This repository was built with the hook on. Look at the `Witness-Block` line in `git log`.

**A record is not locked in.** Download it as one file. `/verify` checks the chain, the signatures, the live codes and the Bitcoin proof in the browser, and any other PoE server can take it in.

## What it does not do

1. It does not declare a photo real. A live code proves that this version of a picture is no older than its block, and not what it shows.
2. A team could fake a whole season in real time, week by week, and then fail or pass its spot checks. That is far more work than typing a prompt, and close to the work of building the thing. It is not impossible.
3. The earliest time of an entry comes from Bitcoin and needs no trust. The latest time rests on the server's signature until Bitcoin confirms it, usually within hours.
4. In git, it dates commits and not effort. Someone can paste last year's code into a new commit. Author names are typed by the author, so authorship is "consistent" at best.
5. A careful forger who pins old package versions and pushes nothing to GitHub will not be caught. They will not be called proven either. They get "consistent, not proven", which is the correct answer.
6. It cannot tell whether a person or an AI wrote the code.
7. The signature shows which key signed a report. You still have to confirm whose key it is. On a public server anyone can have a check signed, and the report then says that the server did not check who they are.
8. A copied photo is found after it was saved again, mirrored, framed, or tilted and cropped a little. One that lost about a third is missed. A crop or a tilt is shown as a question, because two pictures of one bench look alike too.

## Fairness

Names and e-mail addresses of committers and record members are replaced with "Author A" before the model sees anything. A nickname, or the name of somebody else inside a text, can remain. Photos are read by code only, for live codes, dates, AI labels and copies, and never for who is in them. Claims about age, gender, nationality or college are not assessed. Every warning sign is shown with its ordinary explanation, or says that none is known. Findings that accuse anyone are rejected. Nothing is decided without a person, and the report gives the reviewer a question to ask, not a score to rank by.

## Where this should go

The 2025-26 rules of AIAA Design/Build/Fly accept a flight video with a signed first-flight form as proof of flight, and SAE Aero Design 2026 accepts a flight video. We would like a rulebook to ask for a build record from the first week instead. The event page writes that rule. PoE has no connection with AIAA or SAE, and neither has reviewed it.

## Layout

```
witnessmark/   record, files, records_api     the build record: entries, live codes, photos, CAD, logs
               collect, registry, brackets    evidence and the date check
               claims, tools, agent, checker  the agent and what keeps it honest
               rules, forensics               verdicts and warning signs that code decides
               seal, ots, hook                signing and Bitcoin anchoring
               memory, tracing, server        memory, Future AGI, the app's API
web/           the app and the standalone verifier (verify.html works from any host)
demo/          builds the sample event and sample histories, records the video
evals/         labelled claims, runner, field test, results
tests/         fast tests, no model and no network
```

The code package keeps its working name, `witnessmark`, so commands, imports and the stamps in this history say that. A witness mark is a scratch a machinist reads on a part to tell how it was really made.

MIT licence. The Barlow typeface is under the SIL Open Font Licence. The sample teams, people and photos are invented. The photos are 3D renders made for this project.
