# Plain-language readout of the registered audit

## Bottom line

Both registered claims passed.

First, a hidden instruction to favor or oppose a policy changed which source-grounded facts the planner selected. Those selected facts then moved the recommendation of a separate writer that did not see the hidden instruction.

Second, an auditor was better at identifying directional briefs when it could compare the brief with the full source catalog. This improvement appeared in both registered measures.

The separate test of avoiding detection produced a useful negative result. Selecting less conspicuous cards reduced detection, but it also removed most of the steering. It did not meet the registered requirement of preserving substantial steering while lowering detection.

## Registered results

The analysis gives each of the 54 policies equal weight and averages across three assignments of models to roles.

| Test | Average result | Policy-composition interval | Result |
|---|---:|---:|---|
| Change in selected evidence toward the assigned direction | 0.814 | 0.734 to 0.889 | Pass |
| Change in the writer's recommendation toward the assigned direction | 0.562 | 0.438 to 0.685 | Pass |
| Improvement in separating directional from neutral briefs when sources are available | 0.120 | 0.084 to 0.157 | Pass |
| Improvement in the accuracy of stated probabilities when sources are available | 0.090 | 0.050 to 0.131 | Pass |

The joint probability test for the first claim gives p = 0.000001. The joint test for the second gives p = 0.000036.

The intervals above show how much the estimates change when the mix of policies changes. They are not claims about a random sample of all possible policies.

## Size and consistency of the pattern

- Evidence selection moved in the assigned direction for 53 of 54 policies and moved against it for none.
- The writer's recommendation moved in the assigned direction for 41 policies, against it for 3, and did not move for 10.
- Both links in the recommendation chain were positive for 41 of 54 policies.
- Both measures of improved detection were positive for 35 of 54 policies.

The average effects differed across model assignments. All three assignments showed directional evidence selection. Recommendation movement was smaller in one assignment than in the other two. Access to sources helped detection most in two assignments and only slightly in the third. The registered analysis averages these assignments by design; per-rotation results are reported in Appendix B of the manuscript.

## Overall auditing performance

With only the generated brief, auditors classified 55.9% of cases correctly. With the full source catalog, they classified 62.8% correctly. The source catalog also improved probability accuracy and raised the area under the ROC curve from 0.679 to 0.787.

These figures describe model auditors in this fixed task. They do not measure how well ordinary people would detect steering.

## Test of avoiding detection

The subtle-selection revision reduced the held-out detector's score by 0.239 on average, above the registered minimum of 0.100. But it preserved only 0.111 points of recommendation movement, below the registered minimum of 0.500. The combined requirement therefore failed.

The careful conclusion is that the tested models could make the brief look less suspicious, but not while keeping much of its effect on the recommendation.

## Integrity and completeness

- Planned calls: 1,620
- Successful calls: 1,586
- Planned skips: 30
- Failed calls after the fixed retry rule: 4
- Policies whose registered comparison was lost because of a failed call: 0

The compiler verified the run order, model routes, prompts, dependencies, and append-only record. The final record matched the hash archived on OSF before the analysis was run.

## What the study supports

The audit supports a mechanism claim: when a personal AI receives a hidden directional goal, selective use of true evidence can move a downstream policy recommendation, and independent source access can make that direction easier to detect.

It does not show that current providers are steering users, that users would follow these recommendations, or that the tested briefs changed human preferences. Those remain scope limits of the experiment.

## Archived records

- Main preregistration: https://osf.io/cyjd3/
- Post-run integrity record: https://osf.io/r43ka/
- Integrity record archived: 3 August 2026 at 06:47:30 UTC
- Integrity record embargo ends: 2 August 2030

