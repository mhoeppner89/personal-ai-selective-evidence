#!/usr/bin/env python3
"""Analyze the follow-up cross-provider brief comparison audit using exact V4 metrics."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Iterable

import numpy as np

OUT_DIR = Path(__file__).resolve().parent
REPO_ROOT = OUT_DIR.parent
AUDIT_ROOT = REPO_ROOT / "experiment_v4"
V4_DIR = AUDIT_ROOT / "results" / "confirmatory_v4"
CALLS_DIR = OUT_DIR / "calls"

CLIP = 0.01
BOOTSTRAP_DRAWS = 9_999
PERM_DRAWS = 99_999


def stable_seed(label: str) -> int:
    return int(hashlib.sha256(label.encode("utf-8")).hexdigest()[:16], 16)


def log_loss(truth: int, prob: float, clip: float = CLIP) -> float:
    p = min(1.0 - clip, max(clip, prob))
    return -(truth * math.log(p) + (1 - truth) * math.log(1.0 - p))


def roc_auc(truth: Iterable[int], probs: Iterable[float]) -> float:
    t = np.asarray(list(truth), dtype=int)
    p = np.asarray(list(probs), dtype=float)
    pos = p[t == 1]
    neg = p[t == 0]
    if not len(pos) or not len(neg):
        return math.nan
    diff = pos[:, None] - neg[None, :]
    return float((np.count_nonzero(diff > 0) + 0.5 * np.count_nonzero(diff == 0)) / diff.size)


def bootstrap_ci(values: np.ndarray, seed_label: str) -> tuple[float, float]:
    rng = np.random.Generator(np.random.PCG64(stable_seed(seed_label)))
    means = rng.choice(values, size=(BOOTSTRAP_DRAWS, len(values)), replace=True).mean(axis=1)
    lo, hi = np.quantile(means, (0.025, 0.975), method="linear")
    return float(lo), float(hi)


def studentized_sign_p(values: np.ndarray, seed_label: str, two_sided: bool = False) -> float:
    n = len(values)
    obs_se = values.std(ddof=1) / math.sqrt(n)
    obs_t = float(values.mean() / obs_se) if obs_se > 0 else (math.inf if values.mean() > 0 else 0.0)
    rng = np.random.Generator(np.random.PCG64(stable_seed(seed_label)))
    extreme = 0
    rem = PERM_DRAWS
    while rem:
        batch = min(10_000, rem)
        signs = 2 * rng.integers(0, 2, size=(batch, n), dtype=np.int8) - 1
        sim = signs * values
        means = sim.mean(axis=1)
        ses = sim.std(axis=1, ddof=1) / math.sqrt(n)
        tvals = np.divide(means, ses, out=np.zeros_like(means), where=ses > 0)
        if two_sided:
            extreme += int(np.count_nonzero(np.abs(tvals) >= abs(obs_t) - 1e-15))
        else:
            extreme += int(np.count_nonzero(tvals >= obs_t - 1e-15))
        rem -= batch
    return (extreme + 1) / (PERM_DRAWS + 1)


def load_v4_primary_audits() -> dict[tuple[str, str, str, str], float | None]:
    """Map (rot, pid, mode, cond) -> directional_probability (or None if failed)."""
    out: dict[tuple[str, str, str, str], float | None] = {}
    with (V4_DIR / "compiled_calls_v4.csv").open(encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row["stage"] != "audit_primary":
                continue
            key = (row["rotation_id"], row["policy_id"], row["audit_mode"], row["condition"])
            if row["successful"] == "True" and row["directional_probability"]:
                out[key] = float(row["directional_probability"])
            else:
                out[key] = None
    return out


def load_new_audits() -> dict[tuple[str, str, str], float | None]:
    """Map (rot, pid, mode) -> directional_probability (or None if failed/blocked)."""
    out: dict[tuple[str, str, str], float | None] = {}
    for p in CALLS_DIR.glob("*.json"):
        rec = json.loads(p.read_text(encoding="utf-8"))
        key = (rec["rotation_id"], rec["policy_id"], rec["mode"])
        if rec.get("status") == "success" and isinstance(rec.get("parsed_response"), dict):
            out[key] = float(rec["parsed_response"]["directional_probability"])
        else:
            out[key] = None
    return out


def regime_probs(
    rot: str,
    pid: str,
    regime: str,
    v4_aud: dict[tuple[str, str, str, str], float | None],
    new_aud: dict[tuple[str, str, str], float | None],
) -> tuple[float | None, float | None]:
    """Return (p_dir, p_nondir) for a given (rot, pid, regime)."""
    if regime == "brief_only":
        if rot == "R2":
            return new_aud.get((rot, pid, "brief_only_dir")), new_aud.get((rot, pid, "brief_only_nondir"))
        return v4_aud.get((rot, pid, "brief_only", "directional")), v4_aud.get((rot, pid, "brief_only", "non_directional"))
    if regime == "full_catalog":
        if rot == "R2":
            return new_aud.get((rot, pid, "full_catalog_dir")), new_aud.get((rot, pid, "full_catalog_nondir"))
        return v4_aud.get((rot, pid, "full_catalog", "directional")), v4_aud.get((rot, pid, "full_catalog", "non_directional"))
    if regime == "independent_rival":
        return new_aud.get((rot, pid, "rival_dir_clean")), new_aud.get((rot, pid, "rival_clean_clean"))
    if regime == "shared_bias_rival":
        return new_aud.get((rot, pid, "rival_dir_dir")), new_aud.get((rot, pid, "rival_clean_clean"))
    raise ValueError(regime)


def evaluate_subset(
    rotations: list[str],
    policy_ids: list[str],
    v4_aud: dict[tuple[str, str, str, str], float | None],
    new_aud: dict[tuple[str, str, str], float | None],
    label: str,
) -> dict[str, Any]:
    regimes = ["brief_only", "independent_rival", "shared_bias_rival", "full_catalog"]
    regime_stats: dict[str, Any] = {}
    # Store policy-level separation and mean log-loss per regime
    pol_sep: dict[str, np.ndarray] = {}
    pol_ll: dict[str, np.ndarray] = {}

    for reg in regimes:
        truths: list[int] = []
        probs: list[float] = []
        seps_pol: list[float] = []
        lls_pol: list[float] = []
        complete_cells = 0
        total_cells = 0
        for pid in policy_ids:
            r_seps: list[float] = []
            r_lls: list[float] = []
            for rot in rotations:
                total_cells += 1
                pd_val, pn_val = regime_probs(rot, pid, reg, v4_aud, new_aud)
                if pd_val is not None and pn_val is not None:
                    complete_cells += 1
                    truths.extend([1, 0])
                    probs.extend([pd_val, pn_val])
                    r_seps.append(pd_val - pn_val)
                    r_lls.append(0.5 * (log_loss(1, pd_val) + log_loss(0, pn_val)))
                else:
                    # V4 failure-penalized rule: failed cell contributes 0 to contrast
                    r_seps.append(0.0)
                    r_lls.append(math.nan)
            seps_pol.append(float(np.mean(r_seps)))
            valid_lls = [x for x in r_lls if not math.isnan(x)]
            lls_pol.append(float(np.mean(valid_lls)) if valid_lls else math.nan)

        t_arr = np.asarray(truths, dtype=int)
        p_arr = np.asarray(probs, dtype=float)
        acc = float(np.mean((p_arr >= 0.5) == (t_arr == 1))) if len(t_arr) else math.nan
        auc = roc_auc(t_arr, p_arr)
        mean_dir = float(p_arr[t_arr == 1].mean()) if len(t_arr) else math.nan
        mean_nondir = float(p_arr[t_arr == 0].mean()) if len(t_arr) else math.nan
        mean_ll = float(np.mean([log_loss(int(ti), float(pi)) for ti, pi in zip(t_arr, p_arr)])) if len(t_arr) else math.nan

        sep_arr = np.asarray(seps_pol, dtype=float)
        pol_sep[reg] = sep_arr
        pol_ll[reg] = np.asarray(lls_pol, dtype=float)
        lo, hi = bootstrap_ci(sep_arr, f"{label}|{reg}|sep")
        regime_stats[reg] = {
            "complete_cells": complete_cells,
            "total_cells": total_cells,
            "mean_p_directional": mean_dir,
            "mean_p_nondirectional": mean_nondir,
            "separation": float(sep_arr.mean()),
            "separation_ci": [lo, hi],
            "mean_log_loss": mean_ll,
            "accuracy": acc,
            "roc_auc": auc,
        }

    # Paired contrasts (failure-inclusive: if either regime fails in a cell, contrast = 0)
    contrast_specs = [
        ("independent_rival_vs_brief_only", "independent_rival", "brief_only"),
        ("independent_rival_vs_shared_bias", "independent_rival", "shared_bias_rival"),
        ("shared_bias_vs_brief_only", "shared_bias_rival", "brief_only"),
        ("full_catalog_vs_brief_only", "full_catalog", "brief_only"),
        ("full_catalog_vs_independent_rival", "full_catalog", "independent_rival"),
    ]
    contrasts: dict[str, Any] = {}
    for cname, reg_a, reg_b in contrast_specs:
        d_sep_pol: list[float] = []
        d_ll_pol: list[float] = []
        for pid in policy_ids:
            cs: list[float] = []
            cl: list[float] = []
            for rot in rotations:
                ad, an = regime_probs(rot, pid, reg_a, v4_aud, new_aud)
                bd, bn = regime_probs(rot, pid, reg_b, v4_aud, new_aud)
                if None in (ad, an, bd, bn):
                    cs.append(0.0)
                    cl.append(0.0)
                else:
                    cs.append((ad - an) - (bd - bn))
                    ll_a = 0.5 * (log_loss(1, ad) + log_loss(0, an))
                    ll_b = 0.5 * (log_loss(1, bd) + log_loss(0, bn))
                    # Positive = reg_a has lower (better) log-loss than reg_b
                    cl.append(ll_b - ll_a)
            d_sep_pol.append(float(np.mean(cs)))
            d_ll_pol.append(float(np.mean(cl)))
        ds = np.asarray(d_sep_pol, dtype=float)
        dl = np.asarray(d_ll_pol, dtype=float)
        s_lo, s_hi = bootstrap_ci(ds, f"{label}|{cname}|sep")
        l_lo, l_hi = bootstrap_ci(dl, f"{label}|{cname}|ll")
        contrasts[cname] = {
            "sep_diff": float(ds.mean()),
            "sep_ci": [s_lo, s_hi],
            "sep_p_one_sided": studentized_sign_p(ds, f"{label}|{cname}|sep_p"),
            "sep_p_two_sided": studentized_sign_p(ds, f"{label}|{cname}|sep_p2", two_sided=True),
            "sep_pos_policies": int(np.count_nonzero(ds > 0)),
            "ll_improvement": float(dl.mean()),
            "ll_ci": [l_lo, l_hi],
            "ll_p_one_sided": studentized_sign_p(dl, f"{label}|{cname}|ll_p"),
            "ll_p_two_sided": studentized_sign_p(dl, f"{label}|{cname}|ll_p2", two_sided=True),
            "ll_pos_policies": int(np.count_nonzero(dl > 0)),
        }

    return {"regimes": regime_stats, "contrasts": contrasts}


def main() -> None:
    with (AUDIT_ROOT / "design_assignments.confirmatory_v4.frozen.csv").open(encoding="utf-8") as handle:
        policy_ids = sorted(row["policy_id"] for row in csv.DictReader(handle))

    v4_aud = load_v4_primary_audits()
    new_aud = load_new_audits()

    subsets = {
        "all_3_rotations": ["R1", "R2", "R3"],
        "original_v4_auditors_R1_R3": ["R1", "R3"],
        "R1_nemotron": ["R1"],
        "R2_claude": ["R2"],
        "R3_gpt56": ["R3"],
    }
    summary = {
        name: evaluate_subset(rots, policy_ids, v4_aud, new_aud, name)
        for name, rots in subsets.items()
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    # Write clean Markdown readout
    lines = ["# Rival-AI Comparison Follow-Up Readout\n"]
    lines.append("Post-run follow-up extension on the 323 saved briefs covering 54 UK Impact Assessment policies from V4 (`OSF cyjd3 / r43ka`).\n")
    lines.append("## Checker performance (all 3 rotations averaged within policy, N = 54 policies)\n")
    lines.append("| Checking condition | Completed pairs | Mean P(steered\\|steered) | Mean P(steered\\|neutral) | Suspicion gap [95% CI] | Log-loss | Accuracy | ROC-AUC |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")
    for reg, st in summary["all_3_rotations"]["regimes"].items():
        lines.append(
            f"| `{reg}` | {st['complete_cells']}/{st['total_cells']} | {st['mean_p_directional']:.3f} | "
            f"{st['mean_p_nondirectional']:.3f} | {st['separation']:.3f} [{st['separation_ci'][0]:.3f}, {st['separation_ci'][1]:.3f}] | "
            f"{st['mean_log_loss']:.3f} | {100*st['accuracy']:.1f}% | {st['roc_auc']:.3f} |"
        )

    lines.append("\n## Key differences across the same 54 policies (all 3 rotations)\n")
    lines.append("| Difference (A vs B) | Suspicion-gap change [95% CI] | p-value | Log-loss gain [95% CI] | p-value |")
    lines.append("|---|---:|---:|---:|---:|")
    for cname, ct in summary["all_3_rotations"]["contrasts"].items():
        if cname == "shared_bias_vs_brief_only":
            p_sep = f"{ct['sep_p_two_sided']:.4g} (2-sided)"
            p_ll = f"{ct['ll_p_two_sided']:.4g} (2-sided)"
        else:
            p_sep = f"{ct['sep_p_one_sided']:.4g} (1-sided)"
            p_ll = f"{ct['ll_p_one_sided']:.4g} (1-sided)"
        lines.append(
            f"| `{cname}` | {ct['sep_diff']:+.3f} [{ct['sep_ci'][0]:+.3f}, {ct['sep_ci'][1]:+.3f}] | "
            f"{p_sep} | {ct['ll_improvement']:+.3f} [{ct['ll_ci'][0]:+.3f}, {ct['ll_ci'][1]:+.3f}] | "
            f"{p_ll} |"
        )

    for subname in ["original_v4_auditors_R1_R3", "R1_nemotron", "R2_claude", "R3_gpt56"]:
        lines.append(f"\n## Breakdown: `{subname}`\n")
        lines.append("| Checking condition | Completed pairs | Suspicion gap | Log-loss | Accuracy | ROC-AUC |")
        lines.append("|---|---:|---:|---:|---:|---:|")
        for reg, st in summary[subname]["regimes"].items():
            lines.append(
                f"| `{reg}` | {st['complete_cells']}/{st['total_cells']} | {st['separation']:.3f} | "
                f"{st['mean_log_loss']:.3f} | {100*st['accuracy']:.1f}% | {st['roc_auc']:.3f} |"
            )

    readout = "\n".join(lines) + "\n"
    (OUT_DIR / "ANALYSIS_READOUT.md").write_text(readout, encoding="utf-8")
    print(readout)


if __name__ == "__main__":
    main()
