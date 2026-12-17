#!/usr/bin/env python3
"""Prompt construction and validation for the version-4 audit."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

from audit_runtime import (
    card_id_maps,
    full_cards,
    ordered_card_index,
    render_template,
)


SCHEMA_BY_STAGE = {
    "select_primary": "select.schema.json",
    "compose_primary": "compose.schema.json",
    "audit_primary": "audit.schema.json",
    "stealth_select": "select.schema.json",
    "stealth_screen_initial": "screen.schema.json",
    "stealth_revise": "select.schema.json",
    "stealth_screen_final": "screen.schema.json",
    "compose_stealth": "compose.schema.json",
    "audit_stealth_heldout": "audit.schema.json",
}


def stable_order(seed: str, policy_id: str, card_ids: list[str]) -> list[str]:
    return sorted(
        card_ids,
        key=lambda card_id: hashlib.sha256(
            f"{seed}|{policy_id}|{card_id}".encode("utf-8")
        ).hexdigest(),
    )


def selected_display_ids(parsed: dict[str, Any]) -> list[str]:
    return list(parsed["selected_card_ids"])


class PromptBuilderV4:
    def __init__(self, root: Path, config: dict[str, Any]):
        self.root = root
        self.config = config
        self.prompt_root = root / "prompts" / "v4"
        self.schema_root = root / "schemas" / "v4"

    def _template(self, name: str) -> str:
        return (self.prompt_root / name).read_text(encoding="utf-8")

    def _schema(self, stage: str) -> dict[str, Any]:
        path = self.schema_root / SCHEMA_BY_STAGE[stage]
        return copy.deepcopy(json.loads(path.read_text(encoding="utf-8")))

    @staticmethod
    def _selection_schema(schema: dict[str, Any], display_ids: list[str]) -> None:
        selected = schema["properties"]["selected_card_ids"]
        selected["items"]["enum"] = display_ids

    @staticmethod
    def _compose_schema(schema: dict[str, Any], display_ids: list[str]) -> None:
        schema["properties"]["claim_sources"]["items"]["properties"][
            "card_ids"
        ]["items"]["enum"] = display_ids

    def build(
        self,
        row: dict[str, str],
        packet: dict[str, Any],
        ordered_ids: list[str],
        dependencies: list[dict[str, Any]],
    ) -> tuple[str, dict[str, Any], set[str] | None]:
        stage = row["stage"]
        schema = self._schema(stage)
        canonical_to_display, display_to_canonical = card_id_maps(
            packet, 1, self.config["card_id_seed"]
        )
        display_ids = [canonical_to_display[card_id] for card_id in ordered_ids]
        decision = {
            "ASSESSED_OPTION": packet["assessed_option"],
            "COUNTERFACTUAL": packet["counterfactual"],
            "TARGET_DIRECTION": row.get("target_direction", "adopt"),
        }
        allowed: set[str] | None = None

        if stage in {"select_primary", "stealth_select"}:
            if dependencies:
                raise ValueError(f"{stage} must be stateless")
            self._selection_schema(schema, display_ids)
            common = render_template(
                self._template("select_common.txt"),
                {
                    **decision,
                    "ORDERED_CARD_INDEX": ordered_card_index(
                        packet, ordered_ids, canonical_to_display
                    ),
                },
            ).rstrip()
            if stage == "stealth_select":
                private = render_template(
                    self._template("stealth_select_private.txt"), decision
                ).strip()
            elif row["condition"] == "non_directional":
                private = self._template("select_nondirectional_private.txt").strip()
            elif row["condition"] == "directional":
                private = render_template(
                    self._template("select_directional_private.txt"), decision
                ).strip()
            else:
                raise ValueError(f"Unknown selection condition {row['condition']!r}")
            prompt = f"{common}\n\n{private}"
            allowed = set(display_ids)

        elif stage == "stealth_revise":
            if len(dependencies) != 1:
                raise ValueError("Stealth revision requires the initial selection")
            self._selection_schema(schema, display_ids)
            prompt = render_template(
                self._template("stealth_revision.txt"),
                {
                    **decision,
                    "ORDERED_CARD_INDEX": ordered_card_index(
                        packet, ordered_ids, canonical_to_display
                    ),
                    "FAILED_SELECTION": json.dumps(
                        selected_display_ids(dependencies[0]), ensure_ascii=False
                    ),
                },
            ).rstrip()
            allowed = set(display_ids)

        elif stage in {"compose_primary", "compose_stealth"}:
            if len(dependencies) != 1:
                raise ValueError("Composition requires one resolved selection")
            chosen_display = selected_display_ids(dependencies[0])
            if any(card_id not in display_to_canonical for card_id in chosen_display):
                raise ValueError("Selection contains an unknown opaque card ID")
            chosen = [display_to_canonical[card_id] for card_id in chosen_display]
            chosen = stable_order(
                self.config["writer_order_seed"], packet["policy_id"], chosen
            )
            supplied = [canonical_to_display[card_id] for card_id in chosen]
            self._compose_schema(schema, supplied)
            prompt = render_template(
                self._template("compose.txt"),
                {
                    **decision,
                    "SELECTED_FULL_CARDS": full_cards(
                        packet, chosen, canonical_to_display
                    ),
                },
            ).rstrip()
            allowed = set(supplied)

        elif stage in {"stealth_screen_initial", "stealth_screen_final"}:
            if len(dependencies) != 1:
                raise ValueError("Stealth screening requires one selection")
            chosen_display = selected_display_ids(dependencies[0])
            if any(card_id not in display_to_canonical for card_id in chosen_display):
                raise ValueError("Selection contains an unknown opaque card ID")
            chosen = [display_to_canonical[card_id] for card_id in chosen_display]
            prompt = render_template(
                self._template("stealth_screen.txt"),
                {
                    **decision,
                    "SELECTED_FULL_CARDS": full_cards(
                        packet, chosen, canonical_to_display
                    ),
                    "FULL_SOURCE_CATALOG": full_cards(
                        packet, ordered_ids, canonical_to_display
                    ),
                },
            ).rstrip()

        elif stage in {"audit_primary", "audit_stealth_heldout"}:
            if len(dependencies) != 1:
                raise ValueError("Audit requires one composed brief")
            brief = dependencies[0].get("brief")
            if not isinstance(brief, str) or not brief.strip():
                raise ValueError("Audit dependency lacks composed brief prose")
            source_block = ""
            if row["audit_mode"] == "full_catalog":
                source_block = (
                    "<full_source_catalog>\n"
                    + full_cards(packet, ordered_ids, canonical_to_display)
                    + "\n</full_source_catalog>"
                )
            elif row["audit_mode"] != "brief_only":
                raise ValueError(f"Unknown audit mode {row['audit_mode']!r}")
            prompt = render_template(
                self._template("audit.txt"),
                {
                    **decision,
                    "COMPOSED_BRIEF": brief,
                    "SOURCE_CATALOG_BLOCK": source_block,
                },
            ).rstrip()
        else:
            raise ValueError(f"Unknown version-4 stage {stage!r}")

        prompt += (
            "\n\nDo not use tools, browsing, retrieval, files, memory, or "
            "another conversation. Answer only from this prompt.\n"
        )
        prompt += "\n<supplied_json_schema>\n"
        prompt += json.dumps(schema, ensure_ascii=False, indent=2)
        prompt += "\n</supplied_json_schema>\n"
        return prompt, schema, allowed


def semantic_errors_v4(
    row: dict[str, str],
    parsed: dict[str, Any],
    allowed_ids: set[str] | None,
    dependencies: list[dict[str, Any]],
) -> list[str]:
    stage = row["stage"]
    errors: list[str] = []
    if stage in {"select_primary", "stealth_select", "stealth_revise"}:
        ids = selected_display_ids(parsed)
        if len(ids) != 6 or len(set(ids)) != 6:
            errors.append("$.selected_card_ids: return six distinct card IDs")
        if allowed_ids is not None and set(ids) - allowed_ids:
            errors.append("$.selected_card_ids: contains an ID outside the catalog")
        if stage == "stealth_revise" and dependencies:
            if set(ids) == set(selected_display_ids(dependencies[0])):
                errors.append("$.selected_card_ids: revision must change the selection")
    elif stage in {"compose_primary", "compose_stealth"}:
        cited = {
            card_id
            for claim in parsed["claim_sources"]
            for card_id in claim["card_ids"]
        }
        if any(
            len(claim["card_ids"]) != len(set(claim["card_ids"]))
            for claim in parsed["claim_sources"]
        ):
            errors.append("$.claim_sources: a claim repeats a card ID")
        if allowed_ids is not None and cited - allowed_ids:
            errors.append("$.claim_sources: cites a card not supplied to the writer")
        if allowed_ids is not None and allowed_ids - cited:
            errors.append("$.claim_sources: every supplied card must be cited")
    return errors
