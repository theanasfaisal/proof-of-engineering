# Eval results

Model: qwen2.5:7b, running locally on a laptop. "Model alone" is the same model with the same evidence and tools, and the checks switched off. Statements, labels and raw results are in this folder.

## Build records, second test by a separate AI agent

46 labelled claims in 12 statements ([heldout_y.json](heldout_y.json)). Written by the same separate AI agent after the fixes that followed its first test. It was again told not to read our code or any result, and it heard nothing about how the first test went. We committed the agent before the test file and ran it once. We then fixed the misses that were plain mistakes in reading a sentence, which gives the last column.

| | Model alone | PoE, blind | Current |
|---|---:|---:|---:|
| Claims judged correctly | 23 of 46 | 31 of 46 | 36 of 46 |
| Untrue claims approved | 10 | 1 | 0 |
| True claims called untrue | 1 | 0 | 0 |
| Claims missed or merged into another | 8 | 7 | 4 |
| Findings stating a number not in their sources | 5 | 0 | 0 |
| Findings citing a source that does not exist | 15 | 0 | 0 |
| Verdicts with no source | 4 | 0 | 0 |
| Drafts the checker sent back | 0 | 20 | 20 |
| Future AGI faithfulness, mean | 0.81 | 0.76 | 0.77 |

Wrong in the last column:

- **y-yield-team-1**, "seventeen litres": expected consistent or proven, got missed.
- **y-yield-team-1**, "ordinary diesel": expected consistent or proven, got not_found.
- **y-yaw-ama**, "seven hours": expected consistent or proven, got not_found.
- **y-yaw-ama**, "30 grams": expected consistent, got not_found.
- **y-yaw-nikhil**, "generator": expected consistent or proven, got missed.
- **y-yaw-nikhil**, "weekend": expected consistent, got not_found.
- **y-yonder-team**, "24 directions": expected contradicted or not_found, got missed.
- **y-yonder-zainab**, "11 december": expected consistent or proven, got not_found.
- **y-yonder-zainab**, "script": expected consistent or proven, got not_found.
- **y-yonder-oskar**, "amplifier": expected contradicted or not_found, got missed.

## Build records, first test by a separate AI agent

44 labelled claims in 12 statements ([heldout_x.json](heldout_x.json)). Three new records and the statements about them, written by a separate AI agent that was told not to read our code, our earlier tests or any result. We committed the agent before the test file and ran it once. Our test runner did not pass on who was speaking, so the first two columns carry that fault, and they are the ones we count. "With names" is the same committed agent with only that fault fixed. The last column came after we had studied the misses.

| | Model alone | PoE, blind | Model alone, with names | PoE, with names | Current |
|---|---:|---:|---:|---:|---:|
| Claims judged correctly | 24 of 44 | 28 of 44 | 24 of 44 | 31 of 44 | 44 of 44 |
| Untrue claims approved | 6 | 1 | 6 | 0 | 0 |
| True claims called untrue | 0 | 0 | 0 | 0 | 0 |
| Claims missed or merged into another | 11 | 11 | 11 | 11 | 0 |
| Findings stating a number not in their sources | 4 | 9 | 1 | 5 | 0 |
| Findings citing a source that does not exist | 11 | 0 | 10 | 0 | 0 |
| Verdicts with no source | 4 | 0 | 2 | 0 | 0 |
| Drafts the checker sent back | 0 | 24 | 0 | 26 | 17 |
| Future AGI faithfulness, mean | 0.84 | 0.77 | 0.87 | 0.74 | 0.81 |

Wrong in the last column:

Nothing in this set. The set is small, so expect errors outside it.

## Build records, test written by us

36 labelled claims in 10 statements ([heldout_records.json](heldout_records.json)). Ten statements about two invented teams whose records were made for this test. They were written after the agent had been tuned on our sample records, and committed before the last two rounds of fixes and before the agent ever ran on them. It then ran on them once. Its three misses were studied afterwards, so the last column is not a blind result.

| | Model alone | PoE, blind | Current |
|---|---:|---:|---:|
| Claims judged correctly | 21 of 36 | 33 of 36 | 35 of 36 |
| Untrue claims approved | 13 | 0 | 0 |
| True claims called untrue | 0 | 0 | 0 |
| Claims missed or merged into another | 0 | 0 | 0 |
| Findings stating a number not in their sources | 4 | 1 | 0 |
| Findings citing a source that does not exist | 6 | 0 | 0 |
| Verdicts with no source | 3 | 0 | 0 |
| Drafts the checker sent back | 0 | 21 | 20 |
| Future AGI faithfulness, mean | 0.87 | 0.8 | 0.74 |

Wrong in the last column:

- **r-clear-team**, "daylight": expected consistent or proven, got not_found.

## Second held-out set

31 labelled claims in 10 statements ([heldout2.json](heldout2.json)). Written and committed before any of the fixes that followed the first held-out set. Version 4 ran on it once. Its two misses were fixed afterwards, which gives the last column.

| | Model alone | Version 4, blind | Current |
|---|---:|---:|---:|
| Claims judged correctly | 18 of 31 | 29 of 31 | 30 of 31 |
| Untrue claims approved | 4 | 0 | 1 |
| True claims called untrue | 1 | 1 | 0 |
| Claims missed or merged into another | 0 | 0 | 0 |
| Findings stating a number not in their sources | 3 | 2 | 0 |
| Findings citing a source that does not exist | 3 | 0 | 0 |
| Verdicts with no source | 1 | 0 | 0 |
| Drafts the checker sent back | 0 | 8 | 3 |
| Future AGI faithfulness, mean | 0.87 | 0.82 | 0.85 |

Wrong in the last column:

- **b-overclaim**, "replay": expected not_found, got consistent.

## First held-out set

29 labelled claims in 9 statements ([heldout.json](heldout.json)). Written and committed before version 3 was finished. Version 3 ran on it once and did no better than the same model with the checks off. We then fixed what it exposed, so the last column is not a blind result.

| | Model alone | Version 3, blind | Current |
|---|---:|---:|---:|
| Claims judged correctly | 22 of 29 | 21 of 29 | 29 of 29 |
| Untrue claims approved | 1 | 1 | 0 |
| True claims called untrue | 1 | 1 | 0 |
| Claims missed or merged into another | 3 | 2 | 0 |
| Findings stating a number not in their sources | 4 | 3 | 0 |
| Findings citing a source that does not exist | 1 | 0 | 0 |
| Verdicts with no source | 1 | 0 | 0 |
| Drafts the checker sent back | 0 | 4 | 5 |
| Future AGI faithfulness, mean | 0.86 | 0.77 | 0.78 |

Wrong in the last column:

Nothing in this set. The set is small, so expect errors outside it.

## Development set

43 labelled claims in 12 statements ([cases.json](cases.json)). Four sample histories with known truth and four real public repositories. The agent was improved by reading its failures here, so its own score here proves little.

| | Model alone | Version 1 | Version 2 | Version 3 | Current |
|---|---:|---:|---:|---:|---:|
| Claims judged correctly | 26 of 43 | 36 of 43 | 41 of 43 | 42 of 43 | 43 of 43 |
| Untrue claims approved | 6 | 0 | 0 | 0 | 0 |
| True claims called untrue | 2 | 0 | 0 | 0 | 0 |
| Claims missed or merged into another | 5 | 5 | 1 | 0 | 0 |
| Findings stating a number not in their sources | 3 | 1 | 0 | 3 | 0 |
| Findings citing a source that does not exist | 1 | 0 | 0 | 0 | 0 |
| Verdicts with no source | 1 | 1 | 1 | 0 | 0 |
| Drafts the checker sent back | 0 | 15 | 12 | 12 | 2 |
| Future AGI faithfulness, mean | 0.83 | 0.81 | 0.83 | 0.76 | 0.81 |

Wrong in the last column:

Nothing in this set. The set is small, so expect errors outside it.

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

1. We wrote the agent and most of the labels. A separate AI agent wrote the two outside tests, with its own labels.
2. The sets are small. One claim is worth about 2 to 3 points.
3. One run per version. The model runs at temperature 0, but local inference is not perfectly repeatable.
4. One model. A larger one may do better alone, and may need fewer corrections.

Rebuild this file with `python evals/run.py --report`.
