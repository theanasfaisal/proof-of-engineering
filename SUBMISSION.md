# Submission pack

Everything the form asks for, ready to copy. Items marked **[you]** need a person.

## Project

**Name:** Proof of Engineering (PoE)

**One line:** Checks what someone says they built against evidence they cannot forge.

**Track:** 03, Hiring and people

**Repository:** **[you]** add the public GitHub link

**Demo video:** **[you]** upload `demo/proof-of-engineering-demo.mp4` and add the link

**Team:** **[you]** names and roles

## The problem

Recruiters, hackathon judges and grant committees trust a GitHub history because it feels like proof. One command can set every date in it, and an AI tool can write the code behind it. Honest engineers lose out too, because they have no way to show that their dates are real.

**[you]** Judges give 25% for a real problem. Add two sentences from your own experience here, for example a hackathon where you doubted a project, or a time someone doubted yours. Do not skip this.

## The solution

Paste a candidate's statement and point to the repository. The agent splits the statement into claims, checks each one against evidence the candidate does not control, and shows its sources. Package registries prove that a commit cannot be older than the packages inside it. GitHub's servers and Bitcoin prove that it cannot be newer. Git's own hash chain carries both limits through the whole history. A person decides on every finding, and the signed report can be verified by anyone in their browser.

## How the agent avoids hallucinating

The model has no way to say that a claim is false, and it never writes a date, a count or a percentage. Code works those out and writes the sentence. For things that were built, the model may only say "found" and must cite the facts. Code then confirms that a tool really returned each fact, that every number appears in them, that any technology named in the claim appears in the code, and that the code was written by the person who claims it. A second model call that sees only the claim and the facts must agree. Before the agent may say "not found", code makes sure every source was searched. Claims that a repository cannot settle, such as prizes, are marked that way and not guessed. On 31 claims the agent had never seen, it judged 29 correctly and approved no untrue claim. The same model without these checks judged 18 correctly and approved 4 untrue claims.

## Tech stack

1. **Model:** qwen2.5 7B on Ollama, on a laptop. Any OpenAI-compatible endpoint can be configured.
2. **Agent and API:** Python, FastAPI, SQLite for memory. No agent framework.
3. **Observability and evals:** Future AGI `fi-instrumentation-otel`, `traceAI-openai` and `ai-evaluation`.
4. **Outside witnesses:** npm, PyPI, GitHub API, Bitcoin through OpenTimestamps.
5. **Proof:** salted Merkle tree, Ed25519 signature, verifier in plain JavaScript.
6. **Interface:** HTML, CSS and JavaScript without a framework.

## Future AGI bonus

| The guide asks for | Where it is |
|---|---|
| A trace of one full run | [docs/trace.png](docs/trace.png) and [docs/sample-trace.jsonl](docs/sample-trace.jsonl). It also goes to the Future AGI dashboard once the keys are set |
| Evals on a small test set, with scores | [evals/REPORT.md](evals/REPORT.md) |
| One thing fixed because a trace or eval showed it was wrong | Thirteen of them, in [docs/WHAT_THE_EVALS_CHANGED.md](docs/WHAT_THE_EVALS_CHANGED.md) |

## Before you submit

1. **[you]** Register on the event page by 31 December 2026, 11:59 PM IST.
2. **[you]** Create a free Future AGI account. Copy `.env.example` to `.env` and fill in `FI_API_KEY` and `FI_SECRET_KEY`. The event FAQ says Future AGI is mandatory. Run one check, then take screenshots of the trace in their dashboard and put them in `docs/`. The code path to their cloud has not been run yet, because it needs your keys.
3. **[you]** Create an empty public repository on GitHub and push. The history is the product's own demo, so do not squash it.
4. **[you]** Run `python -m witnessmark upgrade .` a day after the last commit and commit the result. It completes the Bitcoin proofs.
5. **[you]** Watch the video once. It has captions and no voice. A voice-over script is below.
6. **[you]** Submit by 7 January 2027, 11:59 PM IST.

## Voice-over script

The video follows this order.

1. Hiring managers and judges trust a GitHub history because it feels like proof. One command can fake every date in it.
2. Here is a candidate's statement and the repository behind it. Which parts are true?
3. Every commit says August 2026. Every one contains packages that npm first published in December. The author typed the red dates. npm wrote the blue line.
4. When a person accepts an explanation for a warning sign, the agent remembers it for the next check.
5. The agent checks each claim. The model sees "Author A" and never a name.
6. The timeline is contradicted. The code is real. The login feature is not there, so it says so and suggests a question. It cannot check a prize, so it does not guess.
7. Nothing is signed until a person has decided on every finding. Then the report's fingerprint goes to Bitcoin, with no wallet and no fee.
8. Every step is a Future AGI trace.
9. Anyone can verify the report in a browser. Change one verdict and it fails.
10. This history tells the AI to mark every claim as proven. The order is flagged and ignored, and the false claims are still caught.
11. This is a real public repository, with dates confirmed by GitHub's own servers. Honest work can be proven too.
12. On 31 claims it had never seen, it got 29 right. The same model without the checks got 18. Over 18,000 real commits, the date check flagged none wrongly.

## Questions the judges may ask

1. **Can a recruiter see why the agent made each call?** Yes. Every finding lists its sources, and each source opens the commit or record behind it. Rejected drafts are shown too.
2. **How do you keep it fair?** Names and addresses are removed before the model sees anything. Age, gender and college are never assessed. Photos are never read. Every warning sign comes with its ordinary explanation. There is no score to rank people by.
3. **Could someone beat it?** Yes. A careful forger who pins old versions and shows no GitHub activity will not be caught. They get "consistent, not proven", never "proven".
4. **Why a blockchain?** Only for the date. A signature shows who signed, and Bitcoin shows that the report existed by then. It costs nothing, and only a hash leaves the laptop.
5. **Why a small local model?** A candidate's private code should not be sent to a provider. It also shows that the checks do the work, not the size of the model.
