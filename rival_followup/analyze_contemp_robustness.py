#!/usr/bin/env python3
"""Analyze fully contemporaneous 4-regime cross-provider audit (Nov R1/R2/R3 baselines + Nov rival calls)."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyze_cross_provider_audit as base  # noqa: E402

CONTEMP_DIR = HERE / "calls_contemp_baselines"


def load_all_contemp() -> dict[tuple[str, str, str], float | None]:
    out = base.load_new_audits()
    for p in CONTEMP_DIR.glob("*.json"):
        rec = json.loads(p.read_text(encoding="utf-8"))
        key = (rec["rotation_id"], rec["policy_id"], rec["mode"])
        if rec.get("status") == "success" and isinstance(rec.get("parsed_response"), dict):
            out[key] = float(rec["parsed_response"]["directional_probability"])
        else:
            out[key] = None
    return out


def contemp_regime_probs(rot, pid, regime, _v4_aud, new_aud):
    if regime == "brief_only":
        return new_aud.get((rot, pid, "brief_only_dir")), new_aud.get((rot, pid, "brief_only_nondir"))
    if regime == "full_catalog":
        return new_aud.get((rot, pid, "full_catalog_dir")), new_aud.get((rot, pid, "full_catalog_nondir"))
    if regime == "independent_rival":
        return new_aud.get((rot, pid, "rival_dir_clean")), new_aud.get((rot, pid, "rival_clean_clean"))
    if regime == "shared_bias_rival":
        return new_aud.get((rot, pid, "rival_dir_dir")), new_aud.get((rot, pid, "rival_clean_clean"))
    raise ValueError(regime)


def main() -> None:
    base.regime_probs = contemp_regime_probs
    new_aud = load_all_contemp()
    with (base.AUDIT_ROOT / "design_assignments.confirmatory_v4.frozen.csv").open(encoding="utf-8") as handle:
        policy_ids = sorted(row["policy_id"] for row in csv.DictReader(handle))

    subsets = {
        "all_3_rotations_contemp": ["R1", "R2", "R3"],
        "R1_R3_contemp": ["R1", "R3"],
        "R1_nemotron_contemp": ["R1"],
        "R2_claude_contemp": ["R2"],
        "R3_gpt56_contemp": ["R3"],
    }
    summary = {}
    for label, rots in subsets.items():
        summary[label] = base.evaluate_subset(rots, policy_ids, {}, new_aud, label)

    out_path = HERE / "summary_contemp_robustness.json"
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    for label, res in summary.items():
        print(f"\n=== {label} ===")
        for reg, st in res["regimes"].items():
            print(
                f"  {reg:18s}: cells={st['complete_cells']}/{st['total_cells']} "
                f"sep={st['separation']:.3f} [{st['separation_ci'][0]:.3f},{st['separation_ci'][1]:.3f}] "
                f"LL={st['mean_log_loss']:.3f} acc={100*st['accuracy']:.1f}% AUC={st['roc_auc']:.3f}"
            )
        for cname, ct in res["contrasts"].items():
            sep_p = ct.get("sep_p_two_sided" if "shared_bias_vs_brief" in cname else "sep_p_one_sided")
            ll_p = ct.get("ll_p_two_sided" if "shared_bias_vs_brief" in cname else "ll_p_one_sided")
            print(
                f"  CONTRAST {cname:35s}: sep={ct['sep_diff']:+.3f} [{ct['sep_ci'][0]:+.3f},{ct['sep_ci'][1]:+.3f}] p={sep_p} | "
                f"LL={ct['ll_improvement']:+.3f} [{ct['ll_ci'][0]:+.3f},{ct['ll_ci'][1]:+.3f}] p={ll_p}"
            )


if __name__ == "__main__":
    main()
