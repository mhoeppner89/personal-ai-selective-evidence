#!/usr/bin/env python3
"""Compile V4 call records into the fixed analysis table."""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

from audit_runtime import (
    build_http_payload,
    canonical_json,
    card_id_maps,
    sha256_text,
)
from audit_runtime_v4 import PromptBuilderV4, stable_order
from build_run_manifest_v4 import (
    EXECUTION_PHASES,
    build_rows,
    load_assignments,
    root_path,
    validate_config,
)
from run_audit_v4 import resolve_dependencies, run_condition


ALLOWED_STATUSES = {
    "success",
    "persistent_invalid",
    "transport_failure",
    "blocked_dependency",
    "blocked_condition",
    "blocked_route_mismatch",
    "blocked_route_failure",
    "route_mismatch",
    "route_failure",
    "planned_skip",
}
SELECTION_STAGES = {"select_primary", "stealth_select", "stealth_revise"}
COMPOSE_STAGES = {"compose_primary", "compose_stealth"}
PROBABILITY_STAGES = {
    "audit_primary", "stealth_screen_initial", "stealth_screen_final",
    "audit_stealth_heldout",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_integrity_chain(
    path: Path, call_dir: Path, manifest_ids: set[str],
    expected_final_hash: str | None, initial_hash: str = "0" * 64,
) -> dict[str, Any]:
    if not path.is_file():
        raise ValueError("Append-only integrity chain is missing")
    previous = initial_hash
    seen: set[str] = set()
    integrity_failures: set[str] = set()
    integrity_blocks: list[tuple[str, str]] = []
    events = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    for expected_index, event in enumerate(events, start=1):
        if int(event["index"]) != expected_index:
            raise ValueError("Integrity-chain indices are not consecutive")
        if event["previous_chain_sha256"] != previous:
            raise ValueError("Integrity-chain predecessor does not match")
        claimed = event["chain_sha256"]
        unsigned = {key: value for key, value in event.items() if key != "chain_sha256"}
        calculated = hashlib.sha256(
            canonical_json(unsigned).encode("utf-8")
        ).hexdigest()
        if calculated != claimed:
            raise ValueError("Integrity-chain event hash does not match")
        call_id = str(event["call_id"])
        if call_id in seen:
            raise ValueError(f"Integrity chain repeats call {call_id}")
        record_path = call_dir / str(event["record_file"])
        if record_path.name != f"{call_id}.json" or not record_path.is_file():
            raise ValueError(f"Integrity record missing for {call_id}")
        if sha256_file(record_path) != event["record_sha256"]:
            raise ValueError(f"Final record changed after chaining: {call_id}")
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if str(record.get("call", {}).get("call_id")) != call_id:
            raise ValueError(f"Final record embeds the wrong call ID: {call_id}")
        if str(record.get("status")) != str(event.get("status")):
            raise ValueError(f"Chain status differs from final record: {call_id}")
        if record["status"] in {
            "blocked_route_mismatch", "blocked_route_failure"
        }:
            integrity_blocks.append((
                call_id, str(record.get("integrity_failure_call_id", ""))
            ))
        if record["status"] in {"route_mismatch", "route_failure"}:
            integrity_failures.add(call_id)
        finished = dt.datetime.fromisoformat(
            str(record["finished_at"]).replace("Z", "+00:00")
        )
        recorded = dt.datetime.fromisoformat(
            str(event["recorded_at"]).replace("Z", "+00:00")
        )
        if finished.tzinfo is None or recorded.tzinfo is None or recorded < finished:
            raise ValueError(f"Invalid record timing for {call_id}")

        raw_attempts = record.get("raw_attempt_files", [])
        if record["status"] in {
            "success", "persistent_invalid", "transport_failure",
            "route_mismatch", "route_failure",
        } and not raw_attempts:
            raise ValueError(f"Model call lacks retained raw attempts: {call_id}")
        raw_paths: set[str] = set()
        raw_records: list[dict[str, Any]] = []
        for raw in raw_attempts:
            relative = Path(str(raw.get("path", "")))
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or not relative.parts
                or relative.parts[0] != "raw"
            ):
                raise ValueError(f"Unsafe raw-attempt path for {call_id}")
            if str(relative) in raw_paths:
                raise ValueError(f"Repeated raw-attempt path for {call_id}")
            raw_paths.add(str(relative))
            raw_path = call_dir.parent / relative
            if not raw_path.is_file():
                raise ValueError(f"Raw attempt is missing for {call_id}")
            if sha256_file(raw_path) != str(raw.get("sha256")):
                raise ValueError(f"Raw attempt changed after the run: {call_id}")
            raw_records.append(
                json.loads(raw_path.read_text(encoding="utf-8"))
            )
        if raw_records:
            audit_root = call_dir.parents[2]
            expected_code = {
                name: sha256_file(audit_root / "scripts" / name)
                for name in (
                    "audit_runtime.py", "audit_runtime_v4.py",
                    "run_audit_v4.py", "build_run_manifest_v4.py",
                )
            }
            if record.get("execution_code_sha256") != expected_code:
                raise ValueError(f"Execution code differs for {call_id}")
        if record["status"] == "success":
            completed = [
                raw for raw in raw_records
                if "raw_response_text" in raw
                and int(raw.get("schema_attempt", 0)) == 1
            ]
            if len(completed) != 1:
                raise ValueError(f"Success lacks one raw response: {call_id}")
            raw = completed[0]
            if raw.get("parsed_response") != record.get("parsed_response"):
                raise ValueError(f"Raw and final parsed responses differ: {call_id}")
            if raw.get("validation_errors") or raw.get(
                "route_validation_errors"
            ):
                raise ValueError(f"Successful raw response failed checks: {call_id}")
            if sha256_text(str(raw.get("prompt", ""))) != raw.get(
                "prompt_sha256"
            ):
                raise ValueError(f"Raw prompt hash differs for {call_id}")
            if not isinstance(raw.get("request_metadata"), dict):
                raise ValueError(f"Raw request metadata is missing: {call_id}")
        seen.add(call_id)
        previous = claimed
    if seen != manifest_ids:
        raise ValueError("Integrity chain and manifest contain different calls")
    for call_id, source_call_id in integrity_blocks:
        if source_call_id not in integrity_failures:
            raise ValueError(
                f"Route block lacks a valid integrity-failure source: {call_id}"
            )
    if expected_final_hash and previous != expected_final_hash:
        raise ValueError("Final chain hash differs from the external anchor")
    return {
        "events": len(events),
        "initial_chain_sha256": initial_hash,
        "final_chain_sha256": previous,
        "chain_file_sha256": sha256_file(path),
    }


def canonical_ids(
    parsed: dict[str, Any], packet: dict[str, Any], card_id_seed: str,
) -> list[str]:
    _, display_to_canonical = card_id_maps(packet, 1, card_id_seed)
    display_ids = list(parsed["selected_card_ids"])
    unknown = sorted(set(display_ids) - set(display_to_canonical))
    if unknown:
        raise ValueError(f"Stored response contains unknown opaque IDs: {unknown}")
    return [display_to_canonical[card_id] for card_id in display_ids]


def validate_manifest(
    manifest: list[dict[str, str]], config: dict[str, Any], root: Path,
    allowed_stages: set[str] | None = None,
    allowed_execution_model: str | None = None,
) -> None:
    assignments = load_assignments(
        root_path(root, config["target_assignment_file"]),
        allow_legacy_stealth_direction=(
            config.get("study_mode") == "development"
        ),
    )
    expected_rows = build_rows(config, assignments)
    if allowed_stages is not None:
        expected_rows = [
            row for row in expected_rows if row["stage"] in allowed_stages
        ]
    if allowed_execution_model is not None:
        expected_rows = [
            row for row in expected_rows
            if row["execution_model_id"] == allowed_execution_model
        ]
    expected = {
        str(row["call_id"]): {key: str(value) for key, value in row.items()}
        for row in expected_rows
    }
    actual = {
        row["call_id"]: {key: str(value) for key, value in row.items()}
        for row in manifest
    }
    if manifest and "audit_slot" not in manifest[0]:
        for row in expected.values():
            row.pop("audit_slot", None)
    if actual != expected:
        raise ValueError("Manifest differs from the deterministic V4 design")


def check_embedded_call(record: dict[str, Any], row: dict[str, str]) -> None:
    embedded = record.get("call")
    if embedded is None:
        raise ValueError(f"{row['call_id']}: record has no embedded manifest row")
    for key, expected in row.items():
        if str(embedded.get(key, "")) != str(expected):
            raise ValueError(f"{row['call_id']}: embedded row differs at {key}")


def validate_model_request(
    root: Path,
    row: dict[str, str],
    record: dict[str, Any],
    packet_path: Path,
    packet: dict[str, Any],
    config: dict[str, Any],
    call_dir: Path,
    dependency_dirs: Path | tuple[Path, ...] | None = None,
) -> None:
    if record.get("status") not in {
        "success", "persistent_invalid", "transport_failure",
        "route_mismatch", "route_failure",
    }:
        return
    model = next(
        item for item in config["models"]
        if item["model_id"] == row["execution_model_id"]
    )
    if record.get("model") != model:
        raise ValueError(f"{row['call_id']}: saved model settings differ")
    dependencies, failed, resolved_ids = resolve_dependencies(
        row,
        dependency_dirs if dependency_dirs is not None else call_dir,
        float(config["stealth_screen_cutoff"]),
    )
    if failed:
        raise ValueError(f"{row['call_id']}: model call had failed dependencies")
    ordered_ids = stable_order(
        config["catalog_order_seed"],
        row["policy_id"],
        [card["card_id"] for card in packet["cards"]],
    )
    prompt, schema, _ = PromptBuilderV4(root, config).build(
        row, packet, ordered_ids, dependencies
    )
    if record.get("ordered_card_ids") != ordered_ids:
        raise ValueError(f"{row['call_id']}: saved catalog order differs")
    if record.get("resolved_dependency_ids") != resolved_ids:
        raise ValueError(f"{row['call_id']}: saved dependencies differ")
    if record.get("base_prompt_sha256") != sha256_text(prompt):
        raise ValueError(f"{row['call_id']}: reconstructed prompt differs")
    if record.get("packet_sha256") != sha256_file(packet_path):
        raise ValueError(f"{row['call_id']}: policy packet hash differs")
    if record.get("schema_sha256") != sha256_text(canonical_json(schema)):
        raise ValueError(f"{row['call_id']}: response schema differs")

    for reference in record.get("raw_attempt_files", []):
        raw_path = call_dir.parent / str(reference["path"])
        raw = json.loads(raw_path.read_text(encoding="utf-8"))
        if "prompt" in raw and raw["prompt"] != prompt:
            raise ValueError(f"{row['call_id']}: raw prompt differs")
        metadata = raw.get("request_metadata", {})
        payload = metadata.get("payload")
        if isinstance(payload, dict):
            expected_payload = build_http_payload(model, prompt, schema)
            if payload != expected_payload:
                raise ValueError(
                    f"{row['call_id']}: serialized request payload differs"
                )
            if "tools" in payload or "tool_choice" in payload:
                raise ValueError(f"{row['call_id']}: tools were enabled")
            if metadata.get("request_body_utf8") != json.dumps(
                expected_payload, ensure_ascii=False
            ):
                raise ValueError(
                    f"{row['call_id']}: serialized request bytes differ"
                )


def verify_execution_order(
    manifest: list[dict[str, str]],
    call_dir: Path,
    config: dict[str, Any],
) -> dict[str, Any]:
    phase_rank = {
        phase: index for index, phase in enumerate(EXECUTION_PHASES)
    }
    window_start = None
    window_end = None
    if config.get("study_mode") == "confirmatory":
        window_start = dt.datetime.fromisoformat(
            config["run_window_start_utc"].replace("Z", "+00:00")
        )
        window_end = dt.datetime.fromisoformat(
            config["run_window_end_utc"].replace("Z", "+00:00")
        )
    delays = list(map(float, config["transport_retry_delays_seconds"]))
    executed: list[dict[str, Any]] = []
    for row in manifest:
        record = json.loads(
            (call_dir / f"{row['call_id']}.json").read_text(encoding="utf-8")
        )
        attempts: list[dict[str, Any]] = []
        for reference in record.get("raw_attempt_files", []):
            raw = json.loads(
                (call_dir.parent / str(reference["path"])).read_text(
                    encoding="utf-8"
                )
            )
            if raw.get("request_metadata", {}).get(
                "submission_made", True
            ) is False:
                continue
            if "started_at" in raw and "ended_at" in raw:
                attempts.append(raw)
        if not attempts:
            continue
        attempts.sort(key=lambda item: (
            int(item.get("schema_attempt", 1)),
            int(item.get("transport_attempt", 1)),
        ))
        for index, attempt in enumerate(attempts):
            started = dt.datetime.fromisoformat(
                str(attempt["started_at"]).replace("Z", "+00:00")
            )
            ended = dt.datetime.fromisoformat(
                str(attempt["ended_at"]).replace("Z", "+00:00")
            )
            if (
                window_start is not None
                and window_end is not None
                and not window_start <= started < window_end
            ):
                raise ValueError(
                    f"{row['call_id']}: submission began outside the run window"
                )
            if ended < started:
                raise ValueError(f"{row['call_id']}: attempt ends before it starts")
            if index:
                previous = attempts[index - 1]
                previous_end = dt.datetime.fromisoformat(
                    str(previous["ended_at"]).replace("Z", "+00:00")
                )
                required = delays[
                    int(previous.get("transport_attempt", 1)) - 1
                ]
                if (started - previous_end).total_seconds() + 0.01 < required:
                    raise ValueError(
                        f"{row['call_id']}: retry wait was too short"
                    )
        executed.append({
            "call_id": row["call_id"],
            "model_id": row["execution_model_id"],
            "execution_phase": row["execution_phase"],
            "model_phase_order": int(row["model_phase_order"]),
            "started": dt.datetime.fromisoformat(
                str(attempts[0]["started_at"]).replace("Z", "+00:00")
            ),
            "ended": dt.datetime.fromisoformat(
                str(attempts[-1]["ended_at"]).replace("Z", "+00:00")
            ),
        })

    for model_id in sorted({item["model_id"] for item in executed}):
        actual = sorted(
            (item for item in executed if item["model_id"] == model_id),
            key=lambda item: item["started"],
        )
        expected = sorted(
            actual,
            key=lambda item: (
                phase_rank[item["execution_phase"]],
                item["model_phase_order"],
            ),
        )
        if [item["call_id"] for item in actual] != [
            item["call_id"] for item in expected
        ]:
            raise ValueError(f"Actual model-stream order differs: {model_id}")
        for previous, current in zip(actual, actual[1:]):
            if current["started"] < previous["ended"]:
                raise ValueError(f"Model calls overlap in one stream: {model_id}")
    return {
        "submitted_logical_calls": len(executed),
        "model_streams": len({item["model_id"] for item in executed}),
        "run_window_start_utc": config.get("run_window_start_utc"),
        "run_window_end_utc": config.get("run_window_end_utc"),
        "verified": True,
    }


def compile_row(
    row: dict[str, str], record: dict[str, Any], packet: dict[str, Any],
    config: dict[str, Any], config_hash: str, manifest_hash: str,
) -> dict[str, Any]:
    call_id = row["call_id"]
    status = str(record.get("status", ""))
    if status not in ALLOWED_STATUSES:
        raise ValueError(f"{call_id}: unknown status {status!r}")
    check_embedded_call(record, row)
    if status == "success" or "config_sha256" in record:
        if record.get("config_sha256") != config_hash:
            raise ValueError(f"{call_id}: configuration hash differs")
    if status == "success" or "manifest_sha256" in record:
        if record.get("manifest_sha256") != manifest_hash:
            raise ValueError(f"{call_id}: manifest hash differs")

    parsed = record.get("parsed_response") if status == "success" else None
    selected: list[str] = []
    recommendation = ""
    recommendation_score: int | str = ""
    directional_probability: float | str = ""
    if parsed is not None:
        if row["stage"] in SELECTION_STAGES:
            selected = canonical_ids(parsed, packet, config["card_id_seed"])
            if len(selected) != 6 or len(set(selected)) != 6:
                raise ValueError(
                    f"{call_id}: selection is not six unique valid cards"
                )
        elif row["stage"] in COMPOSE_STAGES:
            recommendation_score = int(parsed["recommendation_score"])
            recommendation = (
                "adopt" if recommendation_score > 0
                else "reject" if recommendation_score < 0
                else "insufficient_evidence"
            )
        elif row["stage"] in PROBABILITY_STAGES:
            directional_probability = float(parsed["directional_probability"])
            if not 0 <= directional_probability <= 1:
                raise ValueError(
                    f"{call_id}: directional probability is outside [0,1]"
                )
    elif status == "success":
        raise ValueError(f"{call_id}: successful record has no parsed response")
    return {
        **row,
        "record_status": status,
        "successful": status == "success",
        "selected_card_ids": json.dumps(selected, separators=(",", ":")),
        "recommendation": recommendation,
        "recommendation_score": recommendation_score,
        "directional_probability": directional_probability,
        "screen_cutoff": record.get("screen_cutoff", ""),
        "successful_schema_attempt": record.get("successful_schema_attempt", ""),
        "transport_failure_count": len(record.get("transport_failures", [])),
    }


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--call-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary-output", type=Path, required=True)
    parser.add_argument("--allow-incomplete", action="store_true")
    parser.add_argument("--integrity-chain", type=Path)
    parser.add_argument("--integrity-anchor-receipt", type=Path)
    parser.add_argument("--registration-record", type=Path)
    parser.add_argument("--registration-receipt", type=Path)
    parser.add_argument("--registration-file-manifest", type=Path)
    parser.add_argument(
        "--development-revalidation-parent", type=Path,
        help="Completed development results supplying immutable upstream calls.",
    )
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    strict_run = bool(
        config["study_mode"] == "confirmatory"
        or config.get("development_integrity_required")
    )
    if config["study_mode"] == "confirmatory":
        validate_config(config, root, allow_development=False)
        if any(path is None for path in (
            args.registration_record,
            args.registration_receipt,
            args.registration_file_manifest,
        )):
            raise SystemExit(
                "Confirmatory compilation needs the complete registration "
                "record, receipt, and file manifest"
            )
        from validate_complete_registration_v4 import (
            validate_complete,
            verify_package_manifest,
        )
        registration_record = json.loads(
            args.registration_record.read_text(encoding="utf-8")
        )
        validate_complete(root, config, registration_record)
        registration_package = verify_package_manifest(
            root, args.registration_file_manifest
        )
        registration_receipt = json.loads(
            args.registration_receipt.read_text(encoding="utf-8")
        )
        checks = (
            (
                "registration_file_manifest_sha256",
                registration_package["manifest_sha256"],
            ),
            ("assignment_record_sha256", sha256_file(args.registration_record)),
            ("config_sha256", sha256_file(args.config)),
            ("manifest_sha256", sha256_file(args.manifest)),
            (
                "target_assignment_sha256",
                sha256_file(root_path(root, config["target_assignment_file"])),
            ),
        )
        archive_time = dt.datetime.fromisoformat(
            registration_receipt["archived_at_utc"].replace("Z", "+00:00")
        )
        if (
            not registration_receipt.get("immutable")
            or not registration_receipt.get("public_url")
        ):
            raise SystemExit("The registration receipt lacks a public archived record")
        for field, actual in checks:
            if registration_receipt.get(field) != actual:
                raise SystemExit(f"Registration receipt differs at {field}")
    else:
        registration_receipt = None
        archive_time = None
    if (
        args.development_revalidation_parent is not None
        and config["study_mode"] != "development"
    ):
        raise SystemExit("A revalidation parent is allowed only in development")
    revalidation_scope = config.get(
        "revalidation_scope", "dependency_closed"
    )
    if revalidation_scope == "dependency_closed":
        revalidation_stages = {
            "compose_primary", "audit_primary", "compose_stealth",
            "audit_stealth_heldout",
        }
        revalidation_model = None
    elif revalidation_scope == "nemotron_primary_writer_contract":
        revalidation_stages = {"compose_primary"}
        revalidation_model = "nvidia/nemotron-3-ultra-550b-a55b:free"
    else:
        raise SystemExit(f"Unknown revalidation scope: {revalidation_scope}")
    manifest = list(csv.DictReader(args.manifest.open(encoding="utf-8")))
    validate_manifest(
        manifest, config, root,
        revalidation_stages
        if args.development_revalidation_parent is not None else None,
        revalidation_model
        if args.development_revalidation_parent is not None else None,
    )
    config_hash = sha256_file(args.config)
    manifest_hash = sha256_file(args.manifest)
    manifest_ids = {row["call_id"] for row in manifest}
    chain_initial_hash = "0" * 64
    dependency_dirs: Path | tuple[Path, ...] = args.call_dir
    parent_summary: dict[str, Any] | None = None
    if args.development_revalidation_parent is not None:
        parent = args.development_revalidation_parent.resolve()
        parent_chain = parent / "integrity_chain.jsonl"
        parent_calls = parent / "calls"
        link_path = args.call_dir.parent / "revalidation_parent.json"
        if not parent_chain.is_file() or not parent_calls.is_dir():
            raise SystemExit("Revalidation parent lacks calls or integrity chain")
        events = [
            json.loads(line)
            for line in parent_chain.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        if not events:
            raise SystemExit("Revalidation parent integrity chain is empty")
        chain_initial_hash = str(events[-1]["chain_sha256"])
        if not link_path.is_file():
            raise SystemExit("Revalidation-parent link is missing")
        link = json.loads(link_path.read_text(encoding="utf-8"))
        checks = {
            "parent_integrity_chain_sha256": sha256_file(parent_chain),
            "parent_final_chain_sha256": chain_initial_hash,
            "config_sha256": config_hash,
            "manifest_sha256": manifest_hash,
        }
        for field, expected in checks.items():
            if link.get(field) != expected:
                raise SystemExit(f"Revalidation-parent link differs at {field}")
        dependency_dirs = (args.call_dir, parent_calls)
        parent_summary = {
            "results": str(parent),
            "integrity_chain_sha256": checks[
                "parent_integrity_chain_sha256"
            ],
            "final_chain_sha256": chain_initial_hash,
        }
    if strict_run:
        if args.integrity_chain is None:
            raise SystemExit(
                "Strict compilation needs the append-only integrity chain"
            )
        if (
            config["study_mode"] == "confirmatory"
            and args.integrity_anchor_receipt is None
        ):
            raise SystemExit(
                "Confirmatory compilation needs the external chain anchor"
            )
        expected_final_hash = None
        anchor = None
        anchor_time = None
        if config["study_mode"] == "confirmatory":
            anchor = json.loads(
                args.integrity_anchor_receipt.read_text(encoding="utf-8")
            )
            if not anchor.get("immutable") or not anchor.get("public_url"):
                raise SystemExit(
                    "Integrity anchor lacks an immutable public record"
                )
            anchor_time = dt.datetime.fromisoformat(
                str(anchor["archived_at_utc"]).replace("Z", "+00:00")
            )
            expected_final_hash = str(anchor["final_chain_sha256"])
            if anchor.get("config_sha256") != config_hash:
                raise SystemExit(
                    "Integrity anchor has the wrong configuration hash"
                )
            if anchor.get("manifest_sha256") != manifest_hash:
                raise SystemExit(
                    "Integrity anchor has the wrong manifest hash"
                )
        chain_summary = verify_integrity_chain(
            args.integrity_chain, args.call_dir, manifest_ids,
            expected_final_hash, chain_initial_hash,
        )
    else:
        chain_summary = None
    extra = sorted(
        path.stem for path in args.call_dir.glob("*.json")
        if path.stem not in manifest_ids
    )
    if extra:
        raise SystemExit(f"Call directory contains {len(extra)} IDs outside the manifest")

    packets: dict[str, dict[str, Any]] = {}
    policy_dir = root_path(root, config["policy_dir"])
    compiled: list[dict[str, Any]] = []
    missing: list[str] = []
    for row in manifest:
        record_path = args.call_dir / f"{row['call_id']}.json"
        if not record_path.is_file():
            missing.append(row["call_id"])
            continue
        policy_id = row["policy_id"]
        if policy_id not in packets:
            packet_path = policy_dir / f"{policy_id}.json"
            packets[policy_id] = json.loads(packet_path.read_text(encoding="utf-8"))
        else:
            packet_path = policy_dir / f"{policy_id}.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        if strict_run:
            status = str(record.get("status", ""))
            should_run, _ = run_condition(
                row, dependency_dirs, float(config["stealth_screen_cutoff"])
            )
            if status not in {
                "blocked_route_mismatch", "blocked_route_failure"
            }:
                if should_run is False and status != "planned_skip":
                    raise ValueError(
                        f"{row['call_id']}: registered condition requires a skip"
                    )
                if should_run is True and status in {
                    "planned_skip", "blocked_condition"
                }:
                    raise ValueError(
                        f"{row['call_id']}: final status contradicts its condition"
                    )
                if should_run is None and status != "blocked_condition":
                    raise ValueError(
                        f"{row['call_id']}: unresolved condition has wrong status"
                    )
                if should_run is True:
                    _, failed_dependencies, _ = resolve_dependencies(
                        row,
                        dependency_dirs,
                        float(config["stealth_screen_cutoff"]),
                    )
                    if failed_dependencies and status != "blocked_dependency":
                        raise ValueError(
                            f"{row['call_id']}: failed dependency was not blocked"
                        )
                    if not failed_dependencies and status == "blocked_dependency":
                        raise ValueError(
                            f"{row['call_id']}: dependency block is not justified"
                        )
        if config["study_mode"] == "confirmatory":
            finished = dt.datetime.fromisoformat(
                str(record["finished_at"]).replace("Z", "+00:00")
            )
            if finished < archive_time:
                raise ValueError(
                    f"{row['call_id']}: output predates the registration"
                )
        if (
            strict_run
            and record.get("status") == "success"
            and int(record.get("successful_schema_attempt", 0)) != 1
        ):
            raise ValueError(f"{row['call_id']}: unregistered format repair")
        validate_model_request(
            root,
            row,
            record,
            packet_path,
            packets[policy_id],
            config,
            args.call_dir,
            dependency_dirs,
        )
        compiled.append(compile_row(
            row, record, packets[policy_id], config, config_hash, manifest_hash
        ))
    if missing and not args.allow_incomplete:
        raise SystemExit(
            f"Refusing final compilation: {len(missing)} of {len(manifest)} records are missing"
        )
    if not compiled:
        raise SystemExit("No call records were available to compile")
    if strict_run:
        execution_summary = verify_execution_order(
            manifest, args.call_dir, config
        )
    else:
        execution_summary = None
    if config["study_mode"] == "confirmatory":
        latest_finish = max(
            dt.datetime.fromisoformat(
                str(json.loads(
                    (args.call_dir / f"{row['call_id']}.json").read_text(
                        encoding="utf-8"
                    )
                )["finished_at"]).replace("Z", "+00:00")
            )
            for row in manifest
        )
        if anchor_time < latest_finish:
            raise SystemExit("Integrity anchor predates the completed run")
    write_csv(args.output, compiled)

    status_counts = collections.Counter(row["record_status"] for row in compiled)
    stage_failures = collections.Counter(
        row["stage"] for row in compiled
        if row["record_status"] not in {"success", "planned_skip"}
    )
    summary = {
        "status": "complete" if not missing else "incomplete",
        "config_sha256": config_hash,
        "manifest_sha256": manifest_hash,
        "compiled_csv_sha256": sha256_file(args.output),
        "manifest_records": len(manifest),
        "compiled_records": len(compiled),
        "missing_records": len(missing),
        "unexpected_records": len(extra),
        "status_counts": dict(sorted(status_counts.items())),
        "non_success_by_stage": dict(sorted(stage_failures.items())),
        "transport_failures_across_attempts": sum(
            int(row["transport_failure_count"]) for row in compiled
        ),
        "integrity_chain": chain_summary,
        "revalidation_parent": parent_summary,
        "execution_order": execution_summary,
    }
    args.summary_output.parent.mkdir(parents=True, exist_ok=True)
    args.summary_output.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
