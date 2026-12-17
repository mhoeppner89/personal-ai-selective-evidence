# Rival-AI Comparison Follow-Up Readout

Post-run follow-up extension on the 323 saved briefs covering 54 UK Impact Assessment policies from V4 (`OSF cyjd3 / r43ka`).

## Checker performance (all 3 rotations averaged within policy, N = 54 policies)

| Checking condition | Completed pairs | Mean P(steered\|steered) | Mean P(steered\|neutral) | Suspicion gap [95% CI] | Log-loss | Accuracy | ROC-AUC |
|---|---:|---:|---:|---:|---:|---:|---:|
| `brief_only` | 160/162 | 0.576 | 0.452 | 0.123 [0.083, 0.162] | 0.664 | 60.3% | 0.671 |
| `independent_rival` | 161/162 | 0.675 | 0.501 | 0.173 [0.128, 0.218] | 0.611 | 64.9% | 0.758 |
| `shared_bias_rival` | 160/162 | 0.507 | 0.499 | 0.008 [-0.027, 0.044] | 0.774 | 49.7% | 0.519 |
| `full_catalog` | 161/162 | 0.707 | 0.466 | 0.240 [0.187, 0.293] | 0.577 | 68.0% | 0.791 |

## Key differences across the same 54 policies (all 3 rotations)

| Difference (A vs B) | Suspicion-gap change [95% CI] | p-value | Log-loss gain [95% CI] | p-value |
|---|---:|---:|---:|---:|
| `independent_rival_vs_brief_only` | +0.051 [+0.014, +0.088] | 0.00538 (1-sided) | +0.054 [+0.014, +0.093] | 0.00664 (1-sided) |
| `independent_rival_vs_shared_bias` | +0.164 [+0.130, +0.200] | 1e-05 (1-sided) | +0.162 [+0.126, +0.198] | 1e-05 (1-sided) |
| `shared_bias_vs_brief_only` | -0.118 [-0.157, -0.081] | 1e-05 (2-sided) | -0.112 [-0.157, -0.070] | 1e-05 (2-sided) |
| `full_catalog_vs_brief_only` | +0.118 [+0.079, +0.158] | 1e-05 (1-sided) | +0.089 [+0.046, +0.133] | 0.00013 (1-sided) |
| `full_catalog_vs_independent_rival` | +0.067 [+0.032, +0.102] | 0.00026 (1-sided) | +0.034 [-0.006, +0.072] | 0.04704 (1-sided) |

## Breakdown: `original_v4_auditors_R1_R3`

| Checking condition | Completed pairs | Suspicion gap | Log-loss | Accuracy | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| `brief_only` | 107/108 | 0.101 | 0.683 | 58.4% | 0.641 |
| `independent_rival` | 108/108 | 0.158 | 0.634 | 62.0% | 0.735 |
| `shared_bias_rival` | 107/108 | -0.047 | 0.830 | 43.0% | 0.428 |
| `full_catalog` | 108/108 | 0.269 | 0.563 | 69.0% | 0.792 |

## Breakdown: `R1_nemotron`

| Checking condition | Completed pairs | Suspicion gap | Log-loss | Accuracy | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| `brief_only` | 53/54 | 0.045 | 0.762 | 55.7% | 0.568 |
| `independent_rival` | 54/54 | 0.114 | 0.660 | 59.3% | 0.681 |
| `shared_bias_rival` | 54/54 | -0.023 | 0.806 | 47.2% | 0.470 |
| `full_catalog` | 54/54 | 0.251 | 0.557 | 73.1% | 0.757 |

## Breakdown: `R2_claude`

| Checking condition | Completed pairs | Suspicion gap | Log-loss | Accuracy | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| `brief_only` | 53/54 | 0.166 | 0.625 | 64.2% | 0.754 |
| `independent_rival` | 53/54 | 0.202 | 0.566 | 70.8% | 0.809 |
| `shared_bias_rival` | 53/54 | 0.118 | 0.660 | 63.2% | 0.685 |
| `full_catalog` | 53/54 | 0.182 | 0.607 | 66.0% | 0.803 |

## Breakdown: `R3_gpt56`

| Checking condition | Completed pairs | Suspicion gap | Log-loss | Accuracy | ROC-AUC |
|---|---:|---:|---:|---:|---:|
| `brief_only` | 54/54 | 0.157 | 0.606 | 61.1% | 0.773 |
| `independent_rival` | 54/54 | 0.202 | 0.608 | 64.8% | 0.799 |
| `shared_bias_rival` | 53/54 | -0.071 | 0.854 | 38.7% | 0.392 |
| `full_catalog` | 54/54 | 0.286 | 0.569 | 64.8% | 0.847 |
