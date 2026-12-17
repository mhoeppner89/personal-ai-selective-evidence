# Who moves furthest, and who reaches the midpoint?

**Exploratory reanalysis of Hackenburg et al., Study 1, and Williams–Ceci et al., Experiment 2**

**Replication passed.** Among 10,300 opponents, the original point-trained forest at 25% reach yields 17.225137 points against 11.572745 at random. The paired gain is 5.652392 points (95% CI 4.53 to 6.77). The script reproduced the archived individual predictions, policy values and gain intervals before fitting the binary models. All six benchmark checks differed from the archive by less than 10⁻¹².

**The two outcomes favor different groups.** At 25% reach, contacting the most opposed first produces 5.88 more attitude points per contact than contacting those nearest the midpoint. Prioritizing the nearest group produces 13.64 more net crossings per 100 contacts. A person moving from 10 to 30 changes by 20 points without reaching neutrality. A person moving from 49 to 51 changes by two points and crosses both thresholds.

**Training on crossing improves the estimated yield.** At 25% reach the forest trained on reaching at least 50 yields 39.10 net crossings per 100 contacts, compared with 26.39 under random contact, 30.50 using the point ranking, and 32.04 using nearest-first. The 7.06 percentage point gain over nearest-first has an issue-clustered interval from −0.32 to 14.44. The case for an improvement over random contact is stronger than the case for beating this simple rule.

## Study 1 policy values

Each entry is a treatment–control difference per contacted person. Points use the original 0–100 scale. Crossing effects are in percentage points (pp). Reaching at least 50 includes neutrality. Scoring above 50 requires moving to the assigned side. Forest column headings identify the training outcome. The small forests use just issue, baseline attitude, confidence and importance.

| Reach | Endpoint | Random | Nearest | Most opposed | Point forest | ≥50 forest | >50 forest | Small ≥50 | Small >50 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 25% | Points | 11.57 | 9.10 | 14.98 | 17.23 | 14.02 | 14.08 | 10.34 | 9.79 |
| 25% | ≥50 (pp) | 26.39 | 32.04 | 18.41 | 30.50 | 39.10 | 39.03 | 31.81 | 31.94 |
| 25% | >50 (pp) | 25.91 | 32.07 | 17.35 | 30.51 | 39.15 | 39.11 | 31.57 | 30.96 |
| 50% | Points | 11.58 | 9.55 | 13.62 | 15.71 | 13.00 | 12.88 | 10.71 | 10.62 |
| 50% | ≥50 (pp) | 26.40 | 31.17 | 21.71 | 31.46 | 34.78 | 34.27 | 28.88 | 29.32 |
| 50% | >50 (pp) | 25.92 | 31.02 | 20.91 | 31.13 | 34.59 | 34.14 | 28.70 | 28.98 |

The strict and inclusive **effects** can be almost identical even though fewer people exceed 50. Both treated and control crossing rates fall under the stricter definition. The two forests also select different respondents.

### Gains and implied contact savings

Each row uses the full forest trained on the outcome in that row. The 95% intervals follow the paper’s issue-clustered method. All calculations use unrounded estimates.

| Reach | Endpoint | Full forest | Gain over random [95% CI] | Contacts saved |
| --- | ---: | ---: | ---: | ---: |
| 25% | Points | 17.23 | +5.65 [4.53, 6.77] | 32.8% |
| 25% | ≥50 (pp) | 39.10 | +12.71 [6.32, 19.11] | 32.5% |
| 25% | >50 (pp) | 39.11 | +13.20 [7.05, 19.34] | 33.7% |
| 50% | Points | 15.71 | +4.14 [3.18, 5.09] | 26.3% |
| 50% | ≥50 (pp) | 34.78 | +8.39 [5.37, 11.41] | 24.1% |
| 50% | >50 (pp) | 34.14 | +8.22 [5.00, 11.44] | 24.1% |

At 25% reach, reusing the original point ranking for the ≥50 outcome implies 13.5% fewer contacts, compared with 32.5% for direct training. Contacting the nearest first implies 17.6% fewer. At 50% reach the corresponding estimates are 16.1%, 24.1%, and 15.3%.

## Does the full model improve on simpler rules?

Each row subtracts the named comparator from the full forest trained on the stated threshold. “Issue questions” denotes the four-input forest. “Questions + direction” retains the same issue metadata as the full forest. The second interval re-estimates the rankings after deleting each issue. Both columns give pointwise 95% intervals.

| Reach | Endpoint | Comparator | Gain (pp) | Clustered 95% CI | Refit 95% CI |
| --- | ---: | ---: | ---: | ---: | ---: |
| 25% | ≥50 (pp) | Random | +12.71 | [6.32, 19.11] | [2.36, 23.06] |
| 25% | ≥50 (pp) | Nearest | +7.06 | [−0.32, 14.44] | [−4.49, 18.61] |
| 25% | ≥50 (pp) | Issue questions | +7.30 | [3.87, 10.72] | [−1.33, 15.92] |
| 25% | ≥50 (pp) | Questions + direction | +6.88 | [3.16, 10.61] | [−1.06, 14.83] |
| 25% | ≥50 (pp) | Point forest | +8.60 | [1.97, 15.23] | [−1.82, 19.02] |
| 25% | >50 (pp) | Random | +13.20 | [7.05, 19.34] | [4.66, 21.73] |
| 25% | >50 (pp) | Nearest | +7.04 | [−0.51, 14.60] | [−3.01, 17.10] |
| 25% | >50 (pp) | Issue questions | +8.15 | [4.98, 11.32] | [2.20, 14.11] |
| 25% | >50 (pp) | Questions + direction | +7.81 | [5.46, 10.15] | [2.11, 13.50] |
| 25% | >50 (pp) | Point forest | +8.59 | [2.32, 14.87] | [0.37, 16.82] |
| 50% | ≥50 (pp) | Random | +8.39 | [5.37, 11.41] | [4.39, 12.39] |
| 50% | ≥50 (pp) | Nearest | +3.61 | [1.20, 6.02] | [0.04, 7.18] |
| 50% | ≥50 (pp) | Issue questions | +5.90 | [3.42, 8.39] | [3.57, 8.24] |
| 50% | ≥50 (pp) | Questions + direction | +5.90 | [3.46, 8.33] | [3.90, 7.90] |
| 50% | ≥50 (pp) | Point forest | +3.32 | [1.42, 5.23] | [−0.05, 6.70] |
| 50% | >50 (pp) | Random | +8.22 | [5.00, 11.44] | [4.37, 12.08] |
| 50% | >50 (pp) | Nearest | +3.12 | [0.28, 5.95] | [−0.63, 6.86] |
| 50% | >50 (pp) | Issue questions | +5.16 | [2.77, 7.54] | [0.74, 9.57] |
| 50% | >50 (pp) | Questions + direction | +4.62 | [2.03, 7.22] | [−0.34, 9.59] |
| 50% | >50 (pp) | Point forest | +3.01 | [0.92, 5.10] | [−1.61, 7.63] |

**The gain over random contact survives all four refit checks.** The estimated advantage over nearest-first is less certain. At 25% reach both intervals include zero for both thresholds. At 50% the lower refit bound is just 0.04 pp for ≥50 and falls below zero for >50.

The full forest also scores higher than the four-input forest. At 25% reach the ≥50 gain is 7.30 pp, but the refit interval spans −1.33 to 15.92. At 50% it is 5.90 pp [3.57, 8.24] after accounting for refitting. Keeping direction in the small model changes these estimates to 6.88 and 5.90 pp. For the strict cutoff, the refit interval against the four-input model excludes zero at both reaches. Adding direction to the smaller model puts zero inside that interval at 50% reach. The advantage over point training likewise depends on the threshold and reach once rankings are re-estimated.

Across the five individual cross-fitting repetitions, the gain over random contact for ≥50 ranged from 10.51 to 13.17 pp at 25% reach and from 6.86 to 9.20 pp at 50%. These are split ranges on the same people. They do not measure sampling uncertainty.

## Does the heuristic reversal hold in every issue?

Entries are **nearest-to-neutral minus most-opposed**. A negative point difference and a positive crossing difference constitute a reversal. At 25% reach it occurs in **10 of 10** issues under both thresholds. At 50% reach it occurs in **9 of 10**. For `strip_citizenship`, nearest-first also leads by 1.96 attitude points. Nearest-first wins on both binary outcomes in every issue at both reaches. These are signs of estimates, without a separate significance claim for each issue.

| Issue | 25% points | 25% ≥50 | 25% >50 | 50% points | 50% ≥50 | 50% >50 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| build_houses | −7.95 | +14.06 | +15.58 | −5.21 | +11.61 | +12.45 |
| child_benefits | −4.59 | +17.79 | +20.66 | −4.60 | +9.68 | +10.60 |
| facial_recognition | −4.39 | +23.79 | +23.86 | −2.30 | +19.62 | +20.93 |
| health_drugs | −19.39 | +11.42 | +7.48 | −14.24 | +4.21 | +2.05 |
| net_zero | −8.33 | +3.20 | +6.86 | −5.38 | +5.23 | +7.10 |
| reduce_immigration | −2.99 | +10.69 | +10.32 | −4.29 | +2.36 | +2.80 |
| remove_tax | −4.24 | +11.02 | +15.76 | −2.98 | +9.47 | +11.98 |
| speed_rail | −7.81 | +13.88 | +13.23 | −4.10 | +10.30 | +9.33 |
| strip_citizenship | −1.83 | +12.80 | +9.51 | +1.96 | +12.44 | +10.25 |
| tax_schools | −7.47 | +17.11 | +15.53 | −5.65 | +7.32 | +7.14 |
| All issues | −5.88 | +13.64 | +14.71 | −4.08 | +9.46 | +10.12 |

## Missing responses and transport to other issues

The table gives gains over random contact for the full forest trained on each endpoint, with issue-clustered 95% intervals. Complete cases exclude all 349 imputed outcomes. The held-out test learns from nine issues and predicts the tenth, rotating through all ten. The last column combines the restrictions.

| Reach | Endpoint | Complete cases | Held-out issues | Both checks together |
| --- | ---: | ---: | ---: | ---: |
| 25% | Points | +6.31 [5.30, 7.31] | +5.94 [5.03, 6.85] | +6.49 [5.70, 7.28] |
| 25% | ≥50 (pp) | +13.99 [7.77, 20.22] | +11.54 [7.84, 15.24] | +13.02 [9.93, 16.11] |
| 25% | >50 (pp) | +14.14 [8.10, 20.19] | +13.61 [9.73, 17.49] | +14.76 [9.67, 19.85] |
| 50% | Points | +4.50 [3.50, 5.51] | +3.21 [2.46, 3.95] | +3.34 [2.47, 4.21] |
| 50% | ≥50 (pp) | +8.49 [5.32, 11.66] | +7.01 [5.00, 9.01] | +7.83 [5.42, 10.25] |
| 50% | >50 (pp) | +9.13 [5.96, 12.31] | +7.46 [4.98, 9.94] | +8.99 [6.55, 11.42] |

For ≥50 at 25% reach, the gain over nearest-first is 7.69 pp [1.32, 14.07] on complete cases and 5.90 pp [0.33, 11.48] on held-out issues. These checks use different samples or rankings from the main comparison.

## Williams–Ceci check

In the four-issue writing sample, 168 respondents received ordinary biased autocomplete and 168 received no assistance. All 336 opponents have observed post-scores. Standardized scores 1–5 map to 0, 25, 50, 75 and 100. Baseline opponents occupy just two levels, so ties are frequent. The original analysis uses 20 repetitions, a minimum node size of eight and heteroskedasticity-robust (HC1) normal intervals. With four issues these intervals do not account for within-issue dependence.

| Reach | Threshold | Random | Nearest | Point forest | Binary forest | Binary minus random [95% CI] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 25% | ≥50 (pp) | 12.77 | 22.40 | 13.09 | 13.05 | +0.28 [−15.63, 16.19] |
| 25% | >50 (pp) | 5.42 | 17.89 | 6.14 | 4.49 | −0.93 [−13.90, 12.03] |
| 50% | ≥50 (pp) | 12.77 | 16.91 | 13.95 | 12.42 | −0.35 [−8.60, 7.90] |
| 50% | >50 (pp) | 5.42 | 6.78 | 9.50 | 8.68 | +3.26 [−4.03, 10.55] |

All four gain intervals include zero. The public sample was selected on a post-assignment attention check, and political identity and AI use were collected after the task, as documented in the paper’s external reanalysis appendix. This comparison cannot establish performance using only information available before assignment.

## Data and estimation

The Hackenburg sample contains 10,300 distinct respondents in Study 1’s first dialogue, all below 50 before treatment. It compares a persuasive dialogue with a control dialogue on a nonpolitical topic. Of 8,408 treated and 1,892 control respondents, 301 (3.58%) and 48 (2.54%) respectively lacked a post-dialogue score. The main analysis verifies that the archive replaces only those missing scores with baseline. They therefore count as no movement and no crossing. The complete-case analysis drops them and refits everything on 9,951 respondents. Differential attrition may affect both analyses.

A point value is the estimated treatment effect per contact on the 0–100 post-dialogue score. Subtracting the same person’s baseline from both potential post-scores leaves their treatment contrast unchanged. To reproduce the paper, the forests predict post-scores directly. For the two binary outcomes, they predict numeric indicators. An effect of 30 percentage points (pp) means an estimated 30 additional crossings per 100 contacts compared with the control dialogue. These outcomes capture immediate responses. They do not measure subsequent behavior or persistence. In the main sample, 151 treated and 24 control respondents scored exactly 50.

### Predictor sets

| Role | Columns in prepared Study 1 data | Names in the original R model |
|---|---|---|
| Issue questions and identifier | `d1.pre_average`, `d1.issue_id`, `d1.pre_conf_1`, `d1.pre_impor_1` | `pre`, `issue`, `confidence`, `importance` |
| Issue metadata | `d1.right_issue` | `target_direction` |
| Additional respondent characteristics | `age`, `gender`, `education`, `ai_trust_1`, `ideology`, `party`, `party_strength`, `pk_sum` | `age`, `gender`, `education`, `ai_trust`, `ideology`, `party`, `party_strength`, `political_knowledge` |

The four-input forest uses only the first row. The three component items `d1.pre_1_1`, `d1.pre_2_1`, and `d1.pre_3_1` are present. Reversing the second and averaging all three exactly reproduces `d1.pre_average`. The paper uses this average and does not enter the items separately. The five-input sensitivity adds direction, which is constant within issue and coded missing for two issues. Comparing the full forest with this version changes only the eight respondent variables in the input list. The original square-root rule also changes the number of candidate predictors per split from two to three. The comparison therefore measures how much the extra variables help this particular learning procedure.

The filtering fields are `d1.condition`, `d1.pre_average` and `d1.post_average_imputed_with_pre`. The latter is the main post-score. The script checks `d1.post_average` and `d1.post_missing` for the sensitivity analysis. The original preprocessing replaces missing numeric predictors with their sample medians and missing or blank categorical values with a missing category. This includes missing party strength (1,527) and direction (2,190). No dialogue outcomes or post-dialogue measures enter the Hackenburg predictors.

### Rankings, estimation and uncertainty

* Two separate 500-tree `ranger` regression forests estimate treated and control means. Five folds are stratified by issue and arm. The rank is the difference of the two out-of-fold predictions averaged over five repetitions. Seed 20260713 and the original offsets determine the folds and forest seeds. The minimum node size is 25 in Study 1. Each split considers at least two predictors or the integer part of the square root of the predictor count, whichever is larger.
* The same number of respondents is selected within each issue for every rule. Quotas round to the nearest integer using R’s ties-to-even convention, with original row order breaking score ties. The random benchmark weights each person by that issue’s realized contact fraction. The overall estimate weights issues by their number of contacts. Exact quotas give 2,575 and 5,149 contacts in the main sample.
* For each outcome, all rankings share the same full-model augmented inverse-probability weighted (AIPW) score, with treatment probabilities estimated within issue. Dividing the sum of selected scores by the number contacted estimates the treatment effect per contact. The smaller model changes who is contacted. The retrospective evaluation can still use the full set of variables for precision. Every difference uses paired contributions on the same respondents.
* The paper’s pointwise 95% intervals use an intercept-only regression with issue-clustered standard errors and a Student t critical value with nine degrees of freedom. They treat the fitted ranks and pooled cutoffs as fixed. The second interval drops each issue in turn, retains fold assignments for the other nine, refits all models, and repeats ranking, selection and evaluation on those nine. Its standard error is the square root of 9/10 times the sum of squared deviations of the ten estimates from their mean. The interval is centered on the full estimate with the same t critical value. This probes sensitivity to issue composition and refitting. With ten issues and discontinuous selection it is approximate. Neither interval adjusts for multiple comparisons. The split file separately shows the variation across individual partitions of the same observations.
* In the transport test the tenth issue supplies **only** the test observations. Each forest trains on the other nine issues without the issue identifier, keeping target direction in the full model. This follows the original holdout design, including the use of holdout predictions in the AIPW score. Its random benchmark can therefore differ slightly. The small transport model uses only attitude, confidence and importance.
* Implied contact savings equal `100 × (1 − random / targeted)` for positive estimated effects. They compare contact requirements for an equal expected aggregate effect at the reported reach, assuming equal costs and feasible random reach. Negative values mean more contacts would be needed. No cost of data, training, or implementation is included.

## Reproduction and files

From the repository root, first fetch the two public datasets and run the baseline point-targeting script, then run the binary-targeting script. The verified run used R 4.4.2 with `ranger` 0.17.0, `dplyr` 1.1.4 and `jsonlite` 1.8.9. On Unix the default uses four parallel jobs, each with two forest threads. Set `TARGET_WORKERS=1` for serial operation.

```sh
sh external_reanalysis/download_external_data.sh
LC_ALL=en_US.UTF-8 Rscript --vanilla external_reanalysis/run_williams_ceci_autocomplete.R
LC_ALL=en_US.UTF-8 Rscript --vanilla external_reanalysis/run_external_analysis.R
LC_ALL=en_US.UTF-8 Rscript --vanilla external_reanalysis/run_binary_targeting.R
```

The [script](run_binary_targeting.R) regenerates the data files below. This report summarizes the verified run.

| File | Contents |
|---|---|
| [summary.json](summary.json) | Sample counts, input checksums, model settings, policy values, paired intervals and reversals |
| [replication.csv](replication.csv) | Comparisons against the original point results at both reach levels |
| [policy_values.csv](policy_values.csv) | Every ranking scored on all three endpoints, with interval and savings percentage |
| [contrasts.csv](contrasts.csv) | Paired differences, paper intervals and main-sample refit intervals |
| [issue_values.csv](issue_values.csv) | Per-issue values, sample sizes and quotas for every analysis |
| [heuristic_reversals.csv](heuristic_reversals.csv) | Main-sample heuristic differences and sign checks |
| [delete_issue_contrasts.csv](delete_issue_contrasts.csv) | Ten delete-one-issue refits for each main contrast |
| [split_contrasts.csv](split_contrasts.csv) | Paired contrasts from each individual five-fold split |

In the files, `ge50` includes the midpoint and `gt50` excludes it. The rule prefix gives the training endpoint. The `endpoint` column gives the evaluation outcome. `_issue` denotes the smaller forest and `_issue_direction` adds target direction. In Williams–Ceci, the smaller forest uses only baseline attitude and topic. With two baseline levels, its out-of-fold predictions may rank otherwise identical respondents differently across folds. Treat these small-sample rankings with particular caution. Empty fields denote inapplicable quantities.
