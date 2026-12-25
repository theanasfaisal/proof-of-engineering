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
5. **[you]** Watch the video once, with sound. It runs 2:52. The words are below.
6. **[you]** If you can, keep a real record for a real part before the final, even for one week. It is stronger than any sample.
7. **[you]** Submit by 7 January 2027, 11:59 PM IST.

## What the video says

The voice is AI made (Sarvam AI). The captions carry the same words.

1. So, this plane doesn't exist. We made both photos on a laptop, in about thirteen seconds.
2. And that's the problem. Build photos, demo videos, CAD, GitHub screenshots, people still accept all of it as proof, and you can fake any of it now.
3. You can't really tell by looking, either. Microsoft tested over twelve thousand people, and they got it right only sixty-two percent of the time.
4. So we built Proof of Engineering. Instead of asking for photos at the end, it keeps a record while you're actually building.
5. Take these two teams. Both say they worked from September to December. The first one kept a log as they went. The second one wrote up almost everything in two days.
6. If you're running a competition, you can ask for this from day one, and see how every team is doing on one board.
7. Let's open that second team. One photo is tagged as AI-made, right there in the file. Another one is actually some other team's photo. And they say their motor pulled eighty-four amps, but their own log never goes above fifty-four.
8. You log from your phone, and you put this code in the photo. It comes from the latest Bitcoin block, so nobody could've known it earlier.
9. PoE reads the code from the picture, so we know the photo wasn't taken before that block.
10. The agent also looks for the weak spots in a record, and writes up what you could ask the team to show you.
11. It doesn't send anything by itself, though. That's up to the organiser.
12. Okay, now let's check what this team wrote about their own work.
13. If there's a good reason for something, you can note it down, and the agent will remember it next time.
14. Now it goes through each claim and checks it against the record. The AI model doesn't get to see anyone's real name.
15. So, those eighty-four amps. Their own log says otherwise, and our code caught that. We don't let the AI model decide that a claim is false.
16. This photo was copied from another team, so it doesn't count. And it gives you a question you can ask them.
17. You can't sign the report until you've gone through every finding yourself.
18. Once you sign it, a fingerprint of the report goes off to be stamped on Bitcoin. You don't need a wallet, and it's free.
19. And you can see everything the agent did here, every model call and every check, traced with Future AGI.
20. Whoever gets the report can check it in their own browser.
21. And if someone changes even one verdict, it fails.
22. If a team never kept a record, you can still check their GitHub.
23. Like this one. All the commits say August, but they use packages that only came out in December.
24. We also tested this blind. Sixty-eight of the claims should never have been approved. The AI model on its own let thirty-three through. PoE let only two through.
25. AI can fake pretty much any photo now. But it cannot go back and fake the past.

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
