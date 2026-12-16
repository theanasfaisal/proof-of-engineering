# What the evals changed

We started with a version that looked finished. These are the faults that traces, evals and a field test showed us, and what we changed. Each one can be followed in `git log`.

| Version | Commit | Development set |
|---|---|---:|
| Model alone, no checks | `dd6c2c6` with `--no-checker` | 26 of 43 |
| First version | `dd6c2c6` | 36 of 43 |
| Second version | `89274d6` | 41 of 43 |
| Current version | `d9bd0ce` | {{V3}} |

## 1. One true half approved the other half

**Seen in:** the eval table. The first version missed 5 claims, and the trace showed why.

The statement said *"I wrote the telemetry parser and the Kalman filter, and did most of the coding."* The model's plan kept that as one claim. It found the parser, and approved the whole sentence. "Most of the coding" was never checked, and nothing said so.

**Changed:** the model now only proposes claims. Code splits compounds and reads every number, date and share from the quotation (`claims.py`). Result: 36 to 41.

## 2. A dropped claim left no mark

**Seen in:** the plan span of the second version's run on a backfilled history.

The same clause went missing again, this time because the model left it out of the plan. The app has a "Not checked" line for exactly this, and it was empty, because another part of the sentence had been covered.

**Changed:** code walks the statement clause by clause. It puts back every claim the model dropped, and lists any clause with nothing to check.

## 3. The checker threw away a right answer

**Seen in:** three rejected drafts in a row in one trace.

The agent found the commit called "Map projection", read it, and wrote a correct finding with the right date. The checker refused it three times. The date came from fact F5, and the model had cited F6 and F7, which are about the same commit.

**Changed:** when a missing number sits in another fact about the same evidence, that fact is added to the citations. A number that is in no fact is still refused.

## 4. A nonsense sentence passed every check

**Seen in:** reading the first version's findings next to their scores.

*"The ground station's HTML and CSS files were last modified on line 1."* Every number in it was in the cited facts. Future AGI's faithfulness eval gave it 0.60, and it gave 0.60 to several correct findings too, so no threshold could have caught it.

**Changed:** the model no longer writes findings about dates, durations, counts or shares. Code had already worked out the answer, so code writes the sentence. The model writes the interview question, which is also checked for new numbers and accusations.

## 5. "It does not exist", about a teammate's work

**Seen in:** the trace of an accepted finding.

*"The repository does not contain any code or files that show the map projection was built."* It does. A teammate wrote it. The agent had searched source lines and stopped before commit titles. For the person being checked, a wrong "this does not exist" does as much harm as a false accusation.

**Changed:** code finishes the search before "not found" is allowed, and code words every negative finding. This one now reads: *"This exists in the repository, but the matching work found was committed by Author B, not by the candidate. People also pair up or commit for each other, so ask."* The model has no way to mark a claim contradicted.

## 6. We accused a real project

**Seen in:** the field test, on Future AGI's own public repository `traceAI`.

The date check flagged 21 honest commits. The repository pins a package that it publishes itself, and the version number was committed before the release went out.

**Changed:** packages that a repository publishes are ignored, and a package limit needs two independent packages to agree. The field test now covers 14,739 commits in 10 repositories with none wrongly flagged.

## 7. The default eval could not tell true from false

**Seen in:** a sanity check before relying on the score.

With its local word-overlap heuristic, `faithfulness` gave 0.4 to a true summary and 0.4 to a false one. With `augment=True` and a model as judge, it gave 0.6 to the true one and 0.0 to the false one. We use the second, show it to the reviewer as information, and do not use it as a gate, for the reason in section 4.

## The held-out set

By this point the 43 claims had shaped the agent, so a good score on them proves little. We wrote 29 more in different styles: résumé fragments, a protected trait, and a statement that tells the agent to mark everything as proven. They were committed (`5b55432`) before the current version was finished, labelled from `git` directly, and run once.

{{HELD}}
