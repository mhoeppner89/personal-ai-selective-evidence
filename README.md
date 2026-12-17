# Replication Package: *Better Information, Cheaper Capture? Personal AI, Selective Evidence, and Competition*

**Author:** Martin Höppner (`martin.hoeppner@b-tu.de`)

This repository contains the code, data, preregistered protocols, model outputs, and verification scripts needed to reproduce the empirical tables, figures, and reported numbers in the paper. (The upstream screening log of 922 UK Parliament documents used to assemble the 54-policy catalog is summarized in `experiment_v4/PROTOCOL_V4.md`.)

## Repository layout

| Folder | Paper section | Contents |
|---|---|---|
| `experiment_v4/` | Section 3.1–3.2, Tables 2–3, Appendix B (Table 5) | 54 UK Parliament 10-card policy packets (`policies/holdout_v1/`), active V4 prompts and schemas, frozen card coding and assignments, all 1,620 structured V4 call records (`results/confirmatory_v4/calls/`), `compiled_calls_v4.csv`, SHA-256 integrity chain (`integrity_chain.jsonl`), analysis and verification scripts (`analysis/analyze_v4_confirmatory.py`, `analysis/verify_paper_numbers.py`), and anonymized blind source-compliance ratings (`source_compliance/`) |
| `rival_followup/` | Section 3.3, Table 4, Appendix B (Tables 6–7) | Cross-provider brief comparison scripts (`run_cross_provider_audit.py`, `run_contemp_baselines_R1_R3.py`), all 702 planned November follow-up records (697 succeeded, 5 blocked by one missing August brief) in `calls/`, all 432 same-day November baseline records in `calls_contemp_baselines/`, and analysis scripts (`analyze_cross_provider_audit.py`, `analyze_contemp_robustness.py`) |
| `warned_checker_followup/` | Section 3.3, Figure 3, Appendix B (Table 8) | Same-day 2×4 warned-checker and mixed-capture protocol (`PROTOCOL_WARNED_CHECKER.md`), runner (`run_warned_checker.py`), all 1,296 planned December records (1,288 succeeded, 8 blocked by one missing August brief) in `calls/`, and analysis script (`analyze_warned_checker.py`) |
| `external_reanalysis/` | Section 4, Figure 4, Appendix C (Tables 9–10) | Public data fetcher (`download_external_data.sh`), Williams–Ceci Exp. 1 autocomplete script (`run_williams_ceci_autocomplete.R`), continuous-point targeting script (`run_external_analysis.R`), binary midpoint-crossing script (`run_binary_targeting.R`), and saved verification outputs (`REPORT.md`, `williams_ceci_exp1_autocomplete.csv`, `policy_values.csv`, `contrasts.csv`, `heuristic_reversals.csv`, `summary.json`) |

## Quick offline reproduction (Python — no API keys required)

Run the top-level verification script from the repository root to reproduce the V4 experiment, the November rival-AI comparison, the same-day November baseline check, the December warned-checker follow-up, and all cryptographic chain and supplementary paper checks directly from the saved model outputs:

```bash
bash reproduce.sh
```

Requirements: Python 3.10+ with `numpy` and `pandas`.

Individual commands:

```bash
# 1. V4 experiment (Table 3, stealth module, Appendix B diagnostics)
python3 experiment_v4/analysis/analyze_v4_confirmatory.py \
  --config experiment_v4/config/confirmatory_config_v4.json \
  --manifest experiment_v4/run_manifest.confirmatory_v4.csv \
  --compiled-calls experiment_v4/results/confirmatory_v4/compiled_calls_v4.csv \
  --output-dir experiment_v4/results/confirmatory_v4/analysis

# 2. November rival-AI comparison follow-up (Table 4, Appendix Table 6)
python3 rival_followup/analyze_cross_provider_audit.py

# 3. Same-day November baseline robustness check (Appendix Table 7)
python3 rival_followup/analyze_contemp_robustness.py

# 4. Same-day December warned-checker and mixed-capture follow-up (Figure 3, Appendix Table 8)
python3 warned_checker_followup/analyze_warned_checker.py

# 5. Cryptographic SHA-256 chain (1,620 records) and supplementary paper numbers
python3 experiment_v4/analysis/verify_paper_numbers.py
```

## External human-persuasion reanalysis (R)

Third-party public datasets from [Hackenburg et al. (2025)](https://github.com/kobihackenburg/scaling-conversational-AI) and [Williams-Ceci et al. (2026)](https://zenodo.org/records/18048643) are not redistributed inside this repository. All derived CSV/JSON outputs are included in `external_reanalysis/`. To download the verified raw public datasets and re-run all three R scripts from scratch:

```bash
cd external_reanalysis
sh download_external_data.sh
LC_ALL=en_US.UTF-8 Rscript --vanilla run_williams_ceci_autocomplete.R
LC_ALL=en_US.UTF-8 Rscript --vanilla run_external_analysis.R
LC_ALL=en_US.UTF-8 Rscript --vanilla run_binary_targeting.R
```

Verified environment: R 4.4.2 with `tidyverse`, `dplyr` 1.1.4, `fixest`, `ranger` 0.17.0, and `jsonlite` 1.8.9.

## Notes on provenance and privacy

- The preregistration for the 54-policy V4 experiment was deposited on OSF (`https://osf.io/cyjd3/`) on 1 August 2026 before execution on 2 August 2026. The post-run timestamped integrity anchor is deposited at `https://osf.io/r43ka/` (under OSF's embargoed timestamp archive); all 1,620 structured V4 call records and the complete SHA-256 chain (`experiment_v4/results/confirmatory_v4/integrity_chain.jsonl`) are openly hosted here and verified against the anchored final chain digest by `verify_paper_numbers.py`.
- Two local machine file paths in `experiment_v4/calibration/stealth_screen_v4/calibration_report.json` were replaced with repository-relative paths before publication; the pre-redaction file matched the frozen SHA-256 `d43c36c44a9f9bdc463154a2c1171e08324cf856873fecca03f6e8656abc2c3e` recorded in `experiment_v4/config/confirmatory_config_v4.json`.
- Raw provider wire transport dumps (`raw/`) and local API environment files (`.env`) are excluded from this public package; all 1,620 parsed V4 records, all 1,134 planned November follow-up records (697 succeeded + 5 blocked comparison calls, plus 432 succeeded same-day baseline calls), and all 1,296 planned December warned-checker/mixed-capture records (1,288 succeeded + 8 blocked) are included in full.
