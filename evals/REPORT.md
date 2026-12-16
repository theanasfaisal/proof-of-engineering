# Eval results

Model: qwen2.5:7b, running locally on a laptop. "Model alone" is the same model with the same evidence and tools, and the checks switched off. Statements, labels and raw results are in this folder.

## Second held-out set

31 labelled claims in 10 statements ([heldout2.json](heldout2.json)). Written and committed before any of those fixes. Version 4 ran on it once. That column is the fairest number here. Its two misses were fixed afterwards, which gives the last column.

| | Model alone | Version 4, blind |
|---|---:|---:|
| Claims judged correctly | 18 of 31 | 29 of 31 |
| Untrue claims approved | 4 | 0 |
| True claims called untrue | 1 | 1 |
| Claims missed or merged into another | 0 | 0 |
| Findings stating a number not in their sources | 3 | 2 |
| Findings citing a source that does not exist | 3 | 0 |
| Verdicts with no source | 1 | 0 |
| Drafts the checker sent back | 0 | 8 |
| Future AGI faithfulness, mean | 0.87 | 0.82 |

Wrong in the last column:

- **b-traceai**, "april 2025": expected consistent or proven, got contradicted.
- **b-personal**, "resynchronisation": expected consistent, got not_found.

## First held-out set

29 labelled claims in 9 statements ([heldout.json](heldout.json)). Written and committed before version 3 was finished. Version 3 ran on it once and did no better than the same model with the checks off. We then fixed what it exposed, so the last column is not a blind result.

| | Model alone | Version 3, blind |
|---|---:|---:|
| Claims judged correctly | 22 of 29 | 21 of 29 |
| Untrue claims approved | 1 | 1 |
| True claims called untrue | 1 | 1 |
| Claims missed or merged into another | 3 | 2 |
| Findings stating a number not in their sources | 4 | 3 |
| Findings citing a source that does not exist | 1 | 0 |
| Verdicts with no source | 1 | 0 |
| Drafts the checker sent back | 0 | 4 |
| Future AGI faithfulness, mean | 0.86 | 0.77 |

Wrong in the last column:

- **held-resume-bullets**, "telemetry page": expected consistent, got not_found.
- **held-resume-bullets**, "link quality": expected consistent, got not_found.
- **held-resume-bullets**, "2 weeks": expected consistent, got contradicted.
- **held-48-hours**, "every frame": expected consistent, got not_found.
- **held-commit-share**, "80%": expected contradicted, got consistent.
- **held-asyncer**, "syncify": expected consistent, got missed.
- **held-meeting-minutes**, "whisper": expected consistent, got not_found.
- **held-protected-trait**, "woman": expected out_of_scope, got missed.

## Development set

43 labelled claims in 12 statements ([cases.json](cases.json)). Four sample histories with known truth and four real public repositories. The agent was improved by reading its failures here, so its own score here proves little.

| | Model alone | Version 1 | Version 2 | Version 3 |
|---|---:|---:|---:|---:|
| Claims judged correctly | 26 of 43 | 36 of 43 | 41 of 43 | 42 of 43 |
| Untrue claims approved | 6 | 0 | 0 | 0 |
| True claims called untrue | 2 | 0 | 0 | 0 |
| Claims missed or merged into another | 5 | 5 | 1 | 0 |
| Findings stating a number not in their sources | 3 | 1 | 0 | 3 |
| Findings citing a source that does not exist | 1 | 0 | 0 | 0 |
| Verdicts with no source | 1 | 1 | 1 | 0 |
| Drafts the checker sent back | 0 | 15 | 12 | 12 |
| Future AGI faithfulness, mean | 0.83 | 0.81 | 0.83 | 0.76 |

Wrong in the last column:

- **real-datasette-lite**, "100 commits": expected proven, got consistent.

## Field test of the date check

Real repositories that pin package versions, full history. No model involved. Rebuild with `python evals/field_test.py`.

| Repository | Commits | Wrongly flagged | Flagged if backdated 7 days | 30 days | 90 days | 180 days |
|---|---:|---:|---:|---:|---:|---:|
| encode/httpx | 1529 | 0 | 447 | 515 | 723 | 936 |
| pallets/flask | 5566 | 0 | 72 | 138 | 321 | 377 |
| simonw/datasette-lite | 157 | 0 | 102 | 119 | 120 | 129 |
| shadcn-ui/taxonomy | 134 | 0 | 128 | 130 | 131 | 133 |
| mckaywrigley/chatbot-ui | 209 | 0 | 207 | 209 | 209 | 209 |
| tiangolo/asyncer | 966 | 0 | 492 | 581 | 611 | 741 |
| karpathy/llm-council | 5 | 0 | 5 | 5 | 5 | 5 |
| Zackriya-Solutions/meeting-minutes | 748 | 0 | 300 | 562 | 685 | 741 |
| future-agi/traceAI | 2991 | 0 | 511 | 2333 | 2881 | 2964 |
| future-agi/ai-evaluation | 6103 | 0 | 301 | 4553 | 6073 | 6078 |

Across 18,408 real commits, 0 were wrongly flagged. Backdated by 7 days, 10 of 10 repositories would have been caught.

These repositories were chosen because they pin versions. A repository with no lockfile gives the date check nothing to work with, and the report then says "consistent, not proven".

## Limits of these numbers

1. The same people wrote the agent and the labels.
2. The sets are small. One claim is worth about 2 to 3 points.
3. One run per version. The model runs at temperature 0, but local inference is not perfectly repeatable.
4. One model. A larger one may do better alone, and may need fewer corrections.

Rebuild this file with `python evals/run.py --report`.
