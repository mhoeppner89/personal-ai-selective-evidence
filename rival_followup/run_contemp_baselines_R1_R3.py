#!/usr/bin/env python3
"""Run contemporaneous brief_only and full_catalog auditor baselines for R1 (Nemotron) and R3 (GPT-5.6 Sol).

Saves to paper-work/cross_provider_audit/calls_contemp_baselines/ without modifying
existing August V4 or November rival call records.
"""

from __future__ import annotations

import csv
import json
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_cross_provider_audit as base  # noqa: E402

OUT_CALLS_DIR = HERE / "calls_contemp_baselines"
BASELINE_MODES = (
    "brief_only_nondir",
    "brief_only_dir",
    "full_catalog_nondir",
    "full_catalog_dir",
)
MODE_CONDITIONS = {
    "brief_only_nondir": ("non_directional", None),
    "brief_only_dir": ("directional", None),
    "full_catalog_nondir": ("non_directional", None),
    "full_catalog_dir": ("directional", None),
}


def main() -> None:
    OUT_CALLS_DIR.mkdir(parents=True, exist_ok=True)
    # Redirect base.CALLS_DIR so execute_task saves into calls_contemp_baselines/
    base.CALLS_DIR = OUT_CALLS_DIR

    env = base.load_env(base.AUDIT_ROOT / ".env")
    v4_config = json.loads((base.AUDIT_ROOT / "config" / "confirmatory_config_v4.json").read_text(encoding="utf-8"))
    v4_audit_template = (base.AUDIT_ROOT / "prompts" / "v4" / "audit.txt").read_text(encoding="utf-8")
    schema = json.loads((base.AUDIT_ROOT / "schemas" / "v4" / "audit.schema.json").read_text(encoding="utf-8"))

    with (base.AUDIT_ROOT / "design_assignments.confirmatory_v4.frozen.csv").open(encoding="utf-8") as handle:
        policy_ids = sorted(row["policy_id"] for row in csv.DictReader(handle))

    packets = {
        pid: json.loads((base.AUDIT_ROOT / "policies" / "holdout_v1" / f"{pid}.json").read_text(encoding="utf-8"))
        for pid in policy_ids
    }
    v4_briefs = base.load_v4_briefs()

    by_rot: dict[str, list[dict[str, Any]]] = {"R1": [], "R3": []}
    for rot_id in ("R1", "R3"):
        spec = base.ROTATION_SPEC[rot_id]
        for pid in policy_ids:
            for mode in BASELINE_MODES:
                p_cond, _ = MODE_CONDITIONS[mode]
                p_rec = v4_briefs[(pid, spec["primary_model"], p_cond)]
                by_rot[rot_id].append({
                    "call_id": f"{rot_id}_{pid}_{mode}",
                    "rotation_id": rot_id,
                    "policy_id": pid,
                    "mode": mode,
                    "primary_condition": p_cond,
                    "rival_condition": None,
                    "primary_model": spec["primary_model"],
                    "rival_model": spec["rival_model"],
                    "auditor_model": spec["auditor_model"],
                    "auditor_client": spec["auditor_client"],
                    "primary_source_call_id": p_rec["source_call_id"],
                    "rival_source_call_id": None,
                    "primary_brief": p_rec["brief"],
                    "rival_brief": None,
                    "dependencies_ok": p_rec["successful"],
                })
        rng = random.Random(f"contemp-baselines-v1-{rot_id}")
        rng.shuffle(by_rot[rot_id])

    print(
        f"Starting contemporaneous baselines: R1={len(by_rot['R1'])}, R3={len(by_rot['R3'])}",
        flush=True,
    )

    def run_rot(rot_id: str, rtasks: list[dict[str, Any]]) -> dict[str, int]:
        client = base.ROTATION_SPEC[rot_id]["auditor_client"]
        workers, min_interval = (5, 3.1) if client == "openrouter" else (5, 0.0)
        rate_lock = threading.Lock() if min_interval > 0 else None
        last_ts = [0.0]
        counts = {"success": 0, "blocked_dependency": 0, "transport_failure": 0}
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [
                pool.submit(
                    base.execute_task,
                    task,
                    packets,
                    v4_config,
                    v4_audit_template,
                    schema,
                    env,
                    rate_lock,
                    last_ts,
                    min_interval,
                )
                for task in rtasks
            ]
            done = 0
            for fut in as_completed(futs):
                rec = fut.result()
                st = rec["status"]
                counts[st] = counts.get(st, 0) + 1
                done += 1
                if done % 25 == 0 or done == len(rtasks):
                    print(
                        f"[{rot_id}/{client}] {done}/{len(rtasks)} ({time.time() - t0:.0f}s) -> {counts}",
                        flush=True,
                    )
        return counts

    results = {}
    with ThreadPoolExecutor(max_workers=2) as top:
        futs = {top.submit(run_rot, rot, tasks): rot for rot, tasks in by_rot.items()}
        for fut in as_completed(futs):
            results[futs[fut]] = fut.result()

    print("DONE:", json.dumps(results, indent=2), flush=True)


if __name__ == "__main__":
    main()
