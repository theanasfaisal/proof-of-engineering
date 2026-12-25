# Submission pack

Everything the form asks for, ready to copy. Items marked **[you]** need a person.

## Project

**Name:** Proof of Engineering (PoE)

**One line:** AI can fake any photo. It cannot fake the past. PoE is a build record that teams keep while they work, and an agent that checks what people say against it.

**Track:** 03, Hiring and people

**Repository:** https://github.com/theanasfaisal/proof-of-engineering

**Demo video:** **[you]** upload `demo/proof-of-engineering-demo.mp4` to YouTube as unlisted and add the link here and in the README. GitHub does not play the file in the browser. Until then: https://github.com/theanasfaisal/proof-of-engineering/raw/main/demo/proof-of-engineering-demo.mp4

**Team:** **[you]** names and roles

## The problem

AI made build photos, demo videos, CAD files and GitHub screenshots worthless as proof. Every institution that judges a competition, awards a grant or hires an engineer now has a trust problem, because it still decides with exactly those things.

The aircraft on our front page was never built. One laptop rendered its build photo and its flight photo in 13 seconds, from a 3D scene that a script made, and image generators need only a sentence. People can hardly tell: in a Microsoft study with more than 12,500 people, they were right about 62% of images, and a coin gets 50% (https://arxiv.org/abs/2507.18640). The rules have not caught up. The 2025-26 rules of AIAA Design/Build/Fly accept a flight video and a signed form as proof of flight. Honest teams lose the most, because they have nothing to show that a prompt cannot also produce.

**[you]** Judges give 25% for a real problem. Add two sentences from your own experience here, for example from your own competition team: what you had to show as proof, and how easy it would have been to fake. Do not skip this.

## The solution

PoE does not ask whether a photo looks real. It asks when it was made, what came before it, and whether everything else from that week agrees.

1. **Teams keep their record in PoE from day one.** Designs, parts, tests and failures go into a chain in which any later change shows. Each entry holds the newest Bitcoin block, so it cannot be older than it says. The server signs it on arrival and its fingerprint goes into Bitcoin, so it cannot be younger. A live code in a photo sets the earliest time of the picture in the same way.
2. **Organisers see every team on one board.** The agent finds the weakest places in a record and drafts a spot check for each. The organiser decides what is sent.
3. **Anyone can check a statement.** Paste what a team or a candidate claims, and choose a build record, a GitHub repository, or both. The agent splits it into claims, checks each one, and shows its sources. A person decides on every finding, and the signed report can be verified by anyone in a browser.

## How the agent avoids hallucinating

The model has no way to say that a claim is false. Claims about dates, durations, counts and percentages are worked out by code, which also writes the sentence. For things that were built, the model may only say "found" and must cite the facts. Code then confirms that a tool really returned each fact, that every number appears in them or in the claim, and that the work was done by the person who claims it. A second model call that sees only the claim and the facts must agree. Before the agent may say "not found", code makes sure every source was searched. Claims that the evidence cannot settle, such as prizes, are marked that way and not guessed. In four blind tests with 68 claims that nobody should approve, the same model without these checks approved 33. PoE approved 2.

## Tech stack

1. **Model:** qwen2.5 7B on Ollama, on a laptop. Any OpenAI-compatible endpoint can be configured.
2. **Agent and API:** Python, FastAPI, SQLite for records and memory. No agent framework.
3. **Observability and evals:** Future AGI `fi-instrumentation-otel`, `traceAI-openai` and `ai-evaluation`.
4. **Outside witnesses:** Bitcoin through OpenTimestamps and a public block explorer, npm, PyPI, GitHub API.
5. **Reading evidence:** QR codes and metadata in photos, image likeness between teams, STEP files, telemetry logs.
6. **Proof:** hash chain, salted Merkle tree, Ed25519 signature, verifier in plain JavaScript.
7. **Interface:** HTML, CSS and JavaScript without a framework.

## Future AGI bonus

| The guide asks for | Where it is |
|---|---|
| A trace of one full run | [docs/trace.png](docs/trace.png) and [docs/sample-trace.jsonl](docs/sample-trace.jsonl). It also goes to the Future AGI dashboard once the keys are set |
| Evals on a small test set, with scores | [evals/REPORT.md](evals/REPORT.md) |
| One thing fixed because a trace or eval showed it was wrong | Twenty-eight of them, in [docs/WHAT_THE_EVALS_CHANGED.md](docs/WHAT_THE_EVALS_CHANGED.md) |

## Before you submit

1. **[you]** Register on the event page by 31 December 2026, 11:59 PM IST.
2. **[you]** Create a free Future AGI account. Copy `.env.example` to `.env` and fill in `FI_API_KEY` and `FI_SECRET_KEY`. The event FAQ says Future AGI is mandatory. Run one check, then take screenshots of the trace in their dashboard and put them in `docs/`. The code path to their cloud has not been run yet, because it needs your keys.
3. Done: the repository is public. The history is part of the demo, so do not squash or rewrite it.
4. **[you]** Run `python -m witnessmark upgrade .` a day after the last commit and commit the result. It completes the Bitcoin proofs.
5. **[you]** Watch the video once. It has captions and no voice. A voice-over script is below.
6. **[you]** If you can, keep a real record for a real part before the final, even for one week. It is stronger than any sample.
7. **[you]** Submit by 7 January 2027, 11:59 PM IST.

## Voice-over script

The video follows this order.

1. This aircraft was never built. One laptop rendered both photos in 13 seconds.
2. Build photos, demo videos, CAD files and GitHub screenshots still count as proof, in competitions, in grants and in hiring. Every one of them can be faked, and people can hardly tell.
3. So PoE asks for the one thing nobody can make afterwards: a record that was kept while the work was being done.
4. Both teams say they built from September to December. One logged as it worked. The other wrote its season in two days.
5. A competition can ask for the record from day one. The organiser sees every team on one board.
6. In this record, one photo says in its own metadata that AI made it. One belongs to another team. The text says 84 amps, and the team's own log stops at 54.
7. Teams log from a phone. The live code comes from the newest Bitcoin block, so a photo that shows it cannot be older than that block.
8. The agent finds the weakest places in a record and drafts a spot check for each. It sends nothing. The organiser decides.
9. Now the team's own statement. The agent splits it into claims and checks each one. Code does the arithmetic, and the model is not able to call a claim false.
10. It does not accept a copied photo or an AI picture as evidence. It says so, and suggests what to ask.
11. A person decides on every finding. Then the report is signed, and its fingerprint goes into Bitcoin.
12. Every step is a Future AGI trace.
13. Anyone can verify the report in a browser. Change one verdict and it fails.
14. No build record? The agent also checks GitHub. These commits say August, and the packages inside them were published in December.
15. Four blind tests held 68 claims that nobody should approve. The model alone approved 33. PoE approved 2. Over all 157 claims, PoE judged 121 correctly, and the model alone 86.
16. AI can fake any photo. It cannot fake the past.

## Questions the judges may ask

1. **Could somebody paste the live code onto an AI image?** Yes, and we say so. The code proves that the picture is no older than its block, not what it shows. The forger then has to do that every week, with CAD versions and test logs that agree, and answer a spot check for a part that does not exist. A live code turns "fake it the night before" into "fake it all season".
2. **Why not use an AI detector?** A detector estimates from the picture and can be wrong both ways. A date that Bitcoin confirms does not depend on how good the next image model is.
3. **Does this only work if everybody uses PoE?** No. The agent also checks GitHub repositories that were never prepared for it. The record is stronger, and a competition can simply require it.
4. **Is it more work for teams?** An entry is one sentence and a photo, or a file the team already has. Nothing has to be written twice.
5. **Can we see why the agent made each call?** Yes. Every finding lists its sources, and each source opens the entry or commit behind it. Rejected drafts are shown too.
6. **How do you keep it fair?** The names of the people involved are replaced before the model sees anything. Photos are read by code for codes, dates and copies, and never for who is in them. Every warning sign comes with its ordinary explanation, or says that none is known. There is no score to rank people by.
7. **Why a blockchain?** Only as a clock that nobody owns. It costs nothing, there is no wallet, and only a fingerprint leaves the server.
8. **Why a small local model?** A team's unpublished design or a candidate's private code should not be sent to a provider.
9. **Your agent got only two thirds right on the outside tests. Why trust it?** Because of how it is wrong. In all four blind tests it approved 2 of the 68 claims that it should not have approved. Of its 36 wrong answers, 18 only read the claim as another type than the label says, and 15 say "not found" about something true, with a question for the reviewer. A person decides on every finding anyway.
10. **Are you working with AIAA or SAE?** No. They are examples of rules that accept a video as proof. A rulebook that asks for a build record is what we would like to see.
