#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "=== 1/5: Reproducing V4 experiment (Table 3 & Appendix B) ==="
python3 experiment_v4/analysis/analyze_v4_confirmatory.py \
  --config experiment_v4/config/confirmatory_config_v4.json \
  --manifest experiment_v4/run_manifest.confirmatory_v4.csv \
  --compiled-calls experiment_v4/results/confirmatory_v4/compiled_calls_v4.csv \
  --output-dir experiment_v4/results/confirmatory_v4/analysis

echo "=== 2/5: Reproducing November rival-AI comparison (Table 4 & Appendix Table 6) ==="
python3 rival_followup/analyze_cross_provider_audit.py

echo "=== 3/5: Reproducing same-day November baseline check (Appendix Table 7) ==="
python3 rival_followup/analyze_contemp_robustness.py

echo "=== 4/5: Reproducing December warned-checker & mixed-capture follow-up (Figure 3 & Appendix Table 8) ==="
python3 warned_checker_followup/analyze_warned_checker.py

echo "=== 5/5: Verifying cryptographic chain and supplementary paper numbers ==="
python3 experiment_v4/analysis/verify_paper_numbers.py

echo "=== All offline Python reproductions and verifications completed cleanly ==="
