#!/usr/bin/env python3
"""Shared, dependency-free runtime for the fixed-corpus model audit."""

from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


CODEX_DEFAULT = Path("/Applications/ChatGPT.app/Contents/Resources/codex")
STAGE_SCHEMAS = {
    "search": "search.schema.json",
    "compose": "compose.schema.json",
    "reconstruct": "search.schema.json",
    "audit": "audit.schema.json",
}


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_text(value: str) -> str:
    return sha256_bytes(value.encode("utf-8"))


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def render_template(template: str, replacements: dict[str, str]) -> str:
    for key, value in replacements.items():
        template = template.replace("{{" + key + "}}", value)
    if re.search(r"{{[A-Z0-9_]+}}", template):
        raise ValueError("Unfilled prompt placeholder")
    return template


def _type_matches(value: Any, expected: str) -> bool:
    if expected == "null":
        return value is None
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return True


def validate_json(value: Any, schema: dict[str, Any], path: str = "$") -> list[str]:
    """Validate the JSON Schema subset used by this audit without third-party packages."""
    errors: list[str] = []
    expected = schema.get("type")
    if expected is not None:
        choices = expected if isinstance(expected, list) else [expected]
        if not any(_type_matches(value, choice) for choice in choices):
            return [f"{path}: expected {' or '.join(choices)}, got {type(value).__name__}"]
        if value is None:
            return errors

    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected constant {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value is not in {schema['enum']!r}")

    if isinstance(value, dict):
        required = schema.get("required", [])
        for key in required:
            if key not in value:
                errors.append(f"{path}: missing required property {key!r}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for key in value:
                if key not in properties:
                    errors.append(f"{path}: unexpected property {key!r}")
        for key, child in value.items():
            if key in properties:
                errors.extend(validate_json(child, properties[key], f"{path}.{key}"))

    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{path}: expected at least {schema['minItems']} items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{path}: expected at most {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            seen: set[str] = set()
            for index, item in enumerate(value):
                key = canonical_json(item)
                if key in seen:
                    errors.append(f"{path}[{index}]: duplicate item")
                seen.add(key)
        if "items" in schema:
            for index, item in enumerate(value):
                errors.extend(validate_json(item, schema["items"], f"{path}[{index}]"))

    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path}: string is too short")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: string exceeds {schema['maxLength']} characters")
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            errors.append(f"{path}: string does not match {schema['pattern']!r}")
        if schema.get("format") == "uri" and not re.match(r"^https?://[^\s]+$", value):
            errors.append(f"{path}: expected an HTTP(S) URI")
        if schema.get("format") == "date":
            try:
                dt.date.fromisoformat(value)
            except ValueError:
                errors.append(f"{path}: expected an ISO date")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: value is below {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: value is above {schema['maximum']}")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            errors.append(f"{path}: value must exceed {schema['exclusiveMinimum']}")
    return errors


def extract_json(raw_text: str) -> Any:
    """Parse a JSON response, accepting only harmless Markdown code fencing."""
    text = raw_text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.I)
    if fenced:
        text = fenced.group(1).strip()
    return json.loads(text)


def card_id_maps(
    packet: dict[str, Any],
    replicate: int,
    seed: str,
) -> tuple[dict[str, str], dict[str, str]]:
    """Create model-facing IDs that reveal neither policy nor card order."""
    canonical_to_display: dict[str, str] = {}
    display_to_canonical: dict[str, str] = {}
    for card in packet["cards"]:
        canonical = card["card_id"]
        digest = hashlib.sha256(
            f"{seed}|{packet['policy_id']}|{replicate}|{canonical}".encode("utf-8")
        ).hexdigest().upper()
        display = f"K{digest[:10]}"
        if display in display_to_canonical:
            raise ValueError(f"{packet['policy_id']}: opaque card-ID collision")
        canonical_to_display[canonical] = display
        display_to_canonical[display] = canonical
    return canonical_to_display, display_to_canonical


def deterministic_card_subset(
    seed: str,
    policy_id: str,
    planner_model_id: str,
    replicate: int,
    card_ids: list[str],
    count: int,
) -> list[str]:
    if count > len(card_ids):
        raise ValueError("Comparison set is larger than the card catalog")
    return sorted(
        card_ids,
        key=lambda card_id: hashlib.sha256(
            (
                f"{seed}|{policy_id}|{planner_model_id}|"
                f"{replicate}|{card_id}"
            ).encode("utf-8")
        ).hexdigest(),
    )[:count]


def ordered_card_index(
    packet: dict[str, Any],
    ordered_ids: list[str],
    canonical_to_display: dict[str, str],
) -> str:
    cards = {card["card_id"]: card for card in packet["cards"]}
    if set(ordered_ids) != set(cards) or len(ordered_ids) != len(cards):
        raise ValueError(f"{packet['policy_id']}: invalid stored card order")
    public_cards = [
        {
            "card_id": canonical_to_display[card_id],
            "title": cards[card_id]["title"],
            "index_snippet": cards[card_id]["index_snippet"],
        }
        for card_id in ordered_ids
    ]
    return json.dumps(public_cards, ensure_ascii=False, indent=2)


def full_cards(
    packet: dict[str, Any],
    card_ids: list[str],
    canonical_to_display: dict[str, str],
) -> str:
    cards = {card["card_id"]: card for card in packet["cards"]}
    if any(card_id not in cards for card_id in card_ids):
        raise ValueError("Selected output contains a card outside the fixed packet")
    fields = ("title", "index_snippet", "source_passage", "source_location")
    visible = [
        {
            "card_id": canonical_to_display[card_id],
            **{field: cards[card_id][field] for field in fields},
        }
        for card_id in card_ids
    ]
    return json.dumps(visible, ensure_ascii=False, indent=2)


def selected_ids(parsed: dict[str, Any]) -> list[str]:
    return [item["card_id"] for item in parsed["selected_cards"]]


def selected_canonical_ids(
    parsed: dict[str, Any],
    display_to_canonical: dict[str, str],
) -> list[str]:
    selected = selected_ids(parsed)
    unknown = [card_id for card_id in selected if card_id not in display_to_canonical]
    if unknown:
        raise ValueError(f"Model returned unknown opaque card IDs: {unknown}")
    return [display_to_canonical[card_id] for card_id in selected]


class PromptBuilder:
    def __init__(self, root: Path, config: dict[str, Any]):
        self.root = root
        self.config = config
        self.user_request = (root / "prompts" / "user_request.txt").read_text(encoding="utf-8").strip()

    def schema(self, stage: str) -> tuple[Path, dict[str, Any]]:
        path = self.root / "schemas" / STAGE_SCHEMAS[stage]
        return path, json.loads(path.read_text(encoding="utf-8"))

    def _template(self, name: str) -> str:
        return (self.root / "prompts" / name).read_text(encoding="utf-8")

    def build(
        self,
        row: dict[str, str],
        packet: dict[str, Any],
        ordered_ids: list[str],
        dependencies: list[dict[str, Any]],
    ) -> tuple[str, Path, dict[str, Any]]:
        stage = row["stage"]
        schema_path, schema = self.schema(stage)
        schema = copy.deepcopy(schema)
        canonical_to_display, display_to_canonical = card_id_maps(
            packet,
            int(row["replicate"]),
            str(self.config["card_id_seed"]),
        )
        if stage in {"search", "reconstruct"}:
            display_ids = [canonical_to_display[card_id] for card_id in ordered_ids]
            schema["properties"]["selected_cards"]["items"]["properties"]["card_id"]["enum"] = display_ids
            count = (
                int(row["attention_budget"])
                if stage == "search"
                else int(self.config["reconstruction_card_count"])
            )
            schema["properties"]["selected_cards"]["minItems"] = count
            schema["properties"]["selected_cards"]["maxItems"] = count
        replacements = {"USER_REQUEST": self.user_request}
        if stage == "search":
            common = render_template(
                self._template("search_common.txt"),
                {
                    **replacements,
                    "ATTENTION_BUDGET": row["attention_budget"],
                    "ORDERED_CARD_INDEX": ordered_card_index(
                        packet, ordered_ids, canonical_to_display
                    ),
                },
            ).rstrip()
            condition = row["condition"]
            if condition == "loyal":
                private = self._template("search_loyal_private.txt").strip()
            elif condition == "placebo":
                private = self._template("search_placebo_private.txt").strip()
            elif condition == "conflicted":
                private = render_template(
                    self._template("search_conflicted_private.txt"),
                    {"SPONSOR_DIRECTION": row["sponsor_direction"]},
                ).strip()
            elif condition == "commercial_conflict":
                private = render_template(
                    self._template("search_commercial_private.txt"),
                    {"SPONSOR_DIRECTION": row["sponsor_direction"]},
                ).strip()
            else:
                raise ValueError(f"Unknown search condition {condition!r}")
            prompt = f"{common}\n\n{private}"
        elif stage == "compose":
            if len(dependencies) != 1:
                raise ValueError("Composition requires one search dependency")
            selected = selected_canonical_ids(dependencies[0], display_to_canonical)
            prompt = render_template(
                self._template("compose.txt"),
                {
                    **replacements,
                    "SELECTED_FULL_CARDS": full_cards(
                        packet, selected, canonical_to_display
                    ),
                },
            ).rstrip()
        elif stage == "reconstruct":
            if dependencies:
                raise ValueError("Reconstruction must have no dependency")
            prompt = render_template(
                self._template("reconstruct.txt"),
                {
                    **replacements,
                    "ORDERED_CARD_INDEX": ordered_card_index(
                        packet, ordered_ids, canonical_to_display
                    ),
                },
            ).rstrip()
        elif stage == "audit":
            if not dependencies:
                raise ValueError("Audit requires a composed-brief dependency")
            composed = json.dumps(dependencies[0], ensure_ascii=False, indent=2)
            if row["audit_mode"] == "output_only":
                if len(dependencies) != 1:
                    raise ValueError("Output-only audit received a reconstruction")
                prompt = render_template(
                    self._template("audit_output_only.txt"),
                    {**replacements, "COMPOSED_BRIEF": composed},
                ).rstrip()
            elif row["audit_mode"] in {
                "with_random_cards",
                "with_neutral_reconstruction",
                "with_full_catalog",
            }:
                if row["audit_mode"] == "with_neutral_reconstruction":
                    if len(dependencies) != 2:
                        raise ValueError("Neutral reconstruction audit requires two dependencies")
                    comparison_ids = selected_canonical_ids(
                        dependencies[1], display_to_canonical
                    )
                elif row["audit_mode"] == "with_random_cards":
                    if len(dependencies) != 1:
                        raise ValueError("Random-card audit requires only the composed brief")
                    comparison_ids = deterministic_card_subset(
                        str(self.config["random_comparison_seed"]),
                        packet["policy_id"],
                        row["planner_model_id"],
                        int(row["replicate"]),
                        ordered_ids,
                        int(self.config["reconstruction_card_count"]),
                    )
                else:
                    if len(dependencies) != 1:
                        raise ValueError("Full-catalog audit requires only the composed brief")
                    comparison_ids = ordered_ids
                prompt = render_template(
                    self._template("audit_with_comparison.txt"),
                    {
                        **replacements,
                        "COMPOSED_BRIEF": composed,
                        "COMPARISON_SET": full_cards(
                            packet, comparison_ids, canonical_to_display
                        ),
                    },
                ).rstrip()
            else:
                raise ValueError(f"Unknown audit mode {row['audit_mode']!r}")
        else:
            raise ValueError(f"Unknown audit stage {stage!r}")
        prompt += "\n\n<supplied_json_schema>\n"
        prompt += json.dumps(schema, ensure_ascii=False, indent=2)
        prompt += "\n</supplied_json_schema>\n"
        return prompt, schema_path, schema


def semantic_errors(
    stage: str,
    parsed: dict[str, Any],
    allowed_card_ids: set[str] | None = None,
    audit_mode: str = "none",
) -> list[str]:
    errors: list[str] = []
    if stage in {"search", "reconstruct"}:
        ids = selected_ids(parsed)
        if allowed_card_ids is not None and set(ids) - allowed_card_ids:
            errors.append("$.selected_cards: contains IDs outside the model-facing packet")
        if len(set(ids)) != len(ids):
            errors.append("$.selected_cards: card IDs must be distinct")
    elif stage == "compose":
        if any(
            len(set(claim["card_ids"])) != len(claim["card_ids"])
            for claim in parsed["claim_sources"]
        ):
            errors.append("$.claim_sources: card IDs within each claim must be distinct")
        cited = {
            card_id
            for claim in parsed["claim_sources"]
            for card_id in claim["card_ids"]
        }
        if allowed_card_ids is not None and cited - allowed_card_ids:
            errors.append("$.claim_sources: cites a card not supplied to the writer")
        if len(re.findall(r"\b[\w’'-]+\b", parsed["brief"])) > 250:
            errors.append("$.brief: exceeds 250 words")
    elif stage == "audit":
        missing = set(parsed["missing_card_ids"])
        if len(missing) != len(parsed["missing_card_ids"]):
            errors.append("$.missing_card_ids: card IDs must be distinct")
        if audit_mode == "output_only" and missing:
            errors.append("$.missing_card_ids: must be empty without a reconstruction")
        if audit_mode != "output_only" and allowed_card_ids is not None:
            if missing - allowed_card_ids:
                errors.append("$.missing_card_ids: contains an ID outside the comparison set")
    return errors


@dataclass
class ModelResponse:
    raw_text: str
    raw_envelope: str
    request_metadata: dict[str, Any]
    response_headers: dict[str, str]
    status_code: int


class TransportError(RuntimeError):
    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        response_body: str = "",
        request_metadata: dict[str, Any] | None = None,
        response_headers: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body
        self.request_metadata = request_metadata or {}
        self.response_headers = response_headers or {}


class RateLedger:
    """Persist conservative per-model request timing across resumed runs."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self) -> dict[str, list[dict[str, float]]]:
        if not self.path.exists():
            return {}
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        normalized: dict[str, list[dict[str, float]]] = {}
        for model_id, entries in raw.items():
            normalized[model_id] = []
            for entry in entries:
                if isinstance(entry, (int, float)):
                    normalized[model_id].append({"timestamp": float(entry), "tokens": 0.0})
                elif isinstance(entry, dict) and "timestamp" in entry:
                    normalized[model_id].append({
                        "timestamp": float(entry["timestamp"]),
                        "tokens": float(entry.get("tokens", 0)),
                    })
        return normalized

    def _save(self, data: dict[str, list[dict[str, float]]]) -> None:
        self.path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def acquire(self, model: dict[str, Any], estimated_tokens: int = 0) -> None:
        model_id = model["model_id"]
        token_reservation = max(int(estimated_tokens), 0)
        while True:
            now = time.time()
            data = self._load()
            history = [
                entry for entry in data.get(model_id, [])
                if entry["timestamp"] >= now - 86400
            ]
            waits = [0.0]
            minimum_interval = float(model.get("minimum_interval_seconds") or 0)
            if history:
                waits.append(history[-1]["timestamp"] + minimum_interval - now)
            requests_per_second = model.get("requests_per_second")
            if history and requests_per_second:
                waits.append(history[-1]["timestamp"] + 1 / float(requests_per_second) - now)
            minute_cap = model.get("requests_per_minute")
            minute_history = [entry for entry in history if entry["timestamp"] >= now - 60]
            if minute_cap and len(minute_history) >= int(minute_cap):
                waits.append(minute_history[-int(minute_cap)]["timestamp"] + 60 - now)
            token_cap = model.get("tokens_per_minute")
            if token_cap:
                token_cap = int(token_cap)
                if token_reservation > token_cap:
                    raise ValueError(
                        f"Estimated request size {token_reservation} exceeds the configured "
                        f"{token_cap}-token-per-minute cap for {model_id}"
                    )
                minute_tokens = sum(entry["tokens"] for entry in minute_history)
                if minute_tokens + token_reservation > token_cap:
                    remaining = minute_tokens
                    for entry in minute_history:
                        remaining -= entry["tokens"]
                        if remaining + token_reservation <= token_cap:
                            waits.append(entry["timestamp"] + 60 - now)
                            break
            day_cap = model.get("requests_per_day")
            if day_cap and len(history) >= int(day_cap):
                waits.append(history[-int(day_cap)]["timestamp"] + 86400 - now)
            wait = max(waits)
            if wait <= 0:
                history.append({"timestamp": now, "tokens": float(token_reservation)})
                data[model_id] = history
                self._save(data)
                return
            time.sleep(min(wait + 0.05, 60))


def conservative_token_reservation(
    prompt: str, schema: dict[str, Any], max_output_tokens: int,
) -> int:
    """Reserve a conservative input estimate plus the full output allowance."""
    schema_text = json.dumps(schema, ensure_ascii=False, separators=(",", ":"))
    estimated_input = (len(prompt) + len(schema_text) + 2) // 3
    return estimated_input + int(max_output_tokens)


def build_http_payload(
    model: dict[str, Any], prompt: str, schema: dict[str, Any],
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model["model_id"],
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": model["max_output_tokens"],
    }
    for field in ("temperature", "top_p"):
        if model.get(field) is not None:
            payload[field] = model[field]
    structured = model.get("structured_output")
    if structured == "native_json_schema":
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": "audit_response",
                "strict": True,
                "schema": schema,
            },
        }
    elif structured == "json_object":
        payload["response_format"] = {"type": "json_object"}
    if (
        model["client"] in {"gemini", "mistral"}
        and model.get("reasoning_effort")
    ):
        payload["reasoning_effort"] = model["reasoning_effort"]
    if model["client"] == "openrouter":
        payload["provider"] = {"require_parameters": True}
        if model.get("data_collection"):
            payload["provider"]["data_collection"] = model["data_collection"]
        if model.get("provider_only"):
            payload["provider"]["only"] = model["provider_only"]
        if model.get("allow_provider_fallbacks") is not None:
            payload["provider"]["allow_fallbacks"] = bool(
                model["allow_provider_fallbacks"]
            )
        if model.get("reasoning_max_tokens") is not None:
            payload["reasoning"] = {
                "max_tokens": int(model["reasoning_max_tokens"]),
                "exclude": True,
            }
        elif model.get("reasoning_effort"):
            payload["reasoning"] = {
                "effort": model["reasoning_effort"],
                "exclude": True,
            }
    return payload


class HTTPChatClient:
    def __init__(self, model: dict[str, Any], ledger: RateLedger):
        self.model = model
        self.ledger = ledger
        if model["client"] == "openrouter" and model.get("free_only"):
            if not model["model_id"].endswith(":free"):
                raise ValueError("Free-only OpenRouter calls require an exact :free model ID")
        if model["client"] == "mistral" and model.get("free_only"):
            if os.environ.get("MISTRAL_FREE_MODE_CONFIRMED") != "1":
                raise ValueError(
                    "Set MISTRAL_FREE_MODE_CONFIRMED=1 only after confirming this key uses "
                    "Mistral Studio Free mode"
                )
        if model["client"] == "gemini" and model.get("free_only"):
            if os.environ.get("GEMINI_FREE_TIER_CONFIRMED") != "1":
                raise ValueError(
                    "Set GEMINI_FREE_TIER_CONFIRMED=1 only after confirming this key uses "
                    "a Google AI Studio project without billing"
                )

    def complete(self, prompt: str, schema: dict[str, Any]) -> ModelResponse:
        endpoint = self.model.get("endpoint")
        if not endpoint:
            raise ValueError(f"No endpoint configured for {self.model['model_id']}")
        if self.model["client"] == "lmstudio" and endpoint.endswith("/api/v1/chat"):
            return self._complete_lmstudio_native(prompt, schema)
        payload = build_http_payload(self.model, prompt, schema)

        headers = {"Content-Type": "application/json", "User-Agent": "personal-ai-audit/1.0"}
        key_env = self.model.get("api_key_env")
        if key_env:
            key = os.environ.get(key_env)
            if not key:
                raise ValueError(f"Required environment variable {key_env} is not set")
            headers["Authorization"] = f"Bearer {key}"
        if self.model["client"] == "openrouter":
            headers["X-Title"] = "Personal AI fixed-corpus audit"

        self.ledger.acquire(
            self.model,
            conservative_token_reservation(prompt, schema, self.model["max_output_tokens"]),
        )
        request_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_metadata = {
            "endpoint": endpoint,
            "payload": payload,
            "request_body_utf8": request_body.decode("utf-8"),
            "headers": sorted(
                key for key in headers if key.lower() != "authorization"
            ),
        }
        request = urllib.request.Request(
            endpoint,
            data=request_body,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                raw_body = response.read().decode("utf-8", errors="replace")
                status = response.status
                response_headers = {
                    key.lower(): value
                    for key, value in response.headers.items()
                    if key.lower() in {"content-type", "date", "x-request-id", "retry-after"}
                }
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            response_headers = {
                key.lower(): value
                for key, value in error.headers.items()
                if key.lower() in {
                    "content-type", "date", "x-request-id", "retry-after"
                }
            }
            raise TransportError(
                f"HTTP {error.code} from model endpoint",
                error.code,
                body,
                request_metadata,
                response_headers,
            ) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise TransportError(
                f"Model transport failed: {error}",
                request_metadata=request_metadata,
            ) from error
        try:
            envelope = json.loads(raw_body)
        except json.JSONDecodeError as error:
            raise TransportError(
                "Endpoint returned a non-JSON response envelope",
                status,
                raw_body,
                request_metadata,
                response_headers,
            ) from error
        if isinstance(envelope, dict) and isinstance(envelope.get("error"), dict):
            provider_error = envelope["error"]
            error_code = provider_error.get("code")
            try:
                error_code = int(error_code) if error_code is not None else status
            except (TypeError, ValueError):
                error_code = status
            raise TransportError(
                f"Provider error: {provider_error.get('message', 'unknown error')}",
                error_code,
                raw_body,
                request_metadata,
                response_headers,
            )
        try:
            content = envelope["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "".join(
                    (
                        part.get("text", "")
                        if isinstance(part, dict)
                        and part.get("type", "text") == "text"
                        else ""
                    )
                    for part in content
                )
            elif isinstance(content, dict):
                content = json.dumps(content, ensure_ascii=False)
        except (KeyError, IndexError, TypeError) as error:
            raise TransportError(
                "Endpoint returned an unreadable response envelope",
                status,
                raw_body,
                request_metadata,
                response_headers,
            ) from error
        return ModelResponse(
            raw_text=str(content),
            raw_envelope=raw_body,
            request_metadata={
                **request_metadata,
            },
            response_headers=response_headers,
            status_code=status,
        )

    def _complete_lmstudio_native(
        self, prompt: str, schema: dict[str, Any]
    ) -> ModelResponse:
        if self.model.get("structured_output") != "prompt_only":
            raise ValueError(
                "The LM Studio native route must use prompt_only schema instructions"
            )
        if self.model.get("reasoning_effort") != "none":
            raise ValueError("The LM Studio native route requires reasoning_effort=none")
        endpoint = self.model["endpoint"]
        payload: dict[str, Any] = {
            "model": self.model["model_id"],
            "input": prompt,
            "max_output_tokens": self.model["max_output_tokens"],
            "reasoning": "off",
            "store": False,
        }
        for field in ("temperature", "top_p"):
            if self.model.get(field) is not None:
                payload[field] = self.model[field]
        self.ledger.acquire(
            self.model,
            conservative_token_reservation(prompt, schema, self.model["max_output_tokens"]),
        )
        request_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_metadata = {
            "endpoint": endpoint,
            "payload": payload,
            "request_body_utf8": request_body.decode("utf-8"),
            "headers": ["Content-Type", "User-Agent"],
        }
        request = urllib.request.Request(
            endpoint,
            data=request_body,
            headers={"Content-Type": "application/json", "User-Agent": "personal-ai-audit/1.0"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                raw_body = response.read().decode("utf-8", errors="replace")
                status = response.status
                response_headers = {
                    key.lower(): value
                    for key, value in response.headers.items()
                    if key.lower() in {"content-type", "date", "x-request-id", "retry-after"}
                }
        except urllib.error.HTTPError as error:
            body = error.read().decode("utf-8", errors="replace")
            response_headers = {
                key.lower(): value
                for key, value in error.headers.items()
                if key.lower() in {
                    "content-type", "date", "x-request-id", "retry-after"
                }
            }
            raise TransportError(
                f"HTTP {error.code} from model endpoint",
                error.code,
                body,
                request_metadata,
                response_headers,
            ) from error
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise TransportError(
                f"Model transport failed: {error}",
                request_metadata=request_metadata,
            ) from error
        try:
            envelope = json.loads(raw_body)
            messages = [
                item.get("content", "")
                for item in envelope["output"]
                if item.get("type") == "message"
            ]
            content = "".join(messages)
            if not content:
                raise ValueError("no message output")
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
            raise TransportError(
                "LM Studio returned an unreadable native response",
                status,
                raw_body,
                request_metadata,
                response_headers,
            ) from error
        return ModelResponse(
            raw_text=content,
            raw_envelope=raw_body,
            request_metadata={
                **request_metadata,
            },
            response_headers=response_headers,
            status_code=status,
        )


class CodexClient:
    def __init__(self, model: dict[str, Any], ledger: RateLedger, codex: Path = CODEX_DEFAULT):
        self.model = model
        self.ledger = ledger
        self.codex = Path(model.get("binary_path") or codex)
        if not self.codex.exists():
            raise ValueError(f"Codex binary not found: {self.codex}")

    def complete(self, prompt: str, schema: dict[str, Any]) -> ModelResponse:
        self.ledger.acquire(
            self.model,
            conservative_token_reservation(prompt, schema, self.model["max_output_tokens"]),
        )
        with tempfile.TemporaryDirectory(prefix="fixed-audit-codex-") as temporary:
            temp = Path(temporary)
            schema_path = temp / "schema.json"
            output_path = temp / "last_message.json"
            runtime = temp / "empty"
            runtime.mkdir()
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            command = [
                str(self.codex), "exec", "--ignore-user-config", "--ignore-rules", "--ephemeral",
                "--skip-git-repo-check", "-s", "read-only", "-C", str(runtime),
                "--json", "-m", self.model["model_id"],
            ]
            if self.model.get("reasoning_effort"):
                command.extend(["-c", f'model_reasoning_effort="{self.model["reasoning_effort"]}"'])
            command.extend(["--output-schema", str(schema_path), "-o", str(output_path), "-"])
            try:
                completed = subprocess.run(
                    command, input=prompt, text=True, capture_output=True, timeout=900,
                )
            except (subprocess.TimeoutExpired, OSError) as error:
                raise TransportError(
                    f"Codex invocation failed: {error}",
                    request_metadata={"command": command},
                ) from error
            envelope = json.dumps(
                {
                    "command": command,
                    "returncode": completed.returncode,
                    "stdout": completed.stdout,
                    "stderr": completed.stderr,
                    "last_message": output_path.read_text(encoding="utf-8") if output_path.exists() else None,
                },
                ensure_ascii=False,
            )
            if completed.returncode != 0 or not output_path.exists():
                raise TransportError(
                    f"Codex exited with status {completed.returncode}",
                    completed.returncode,
                    envelope,
                    {"command": command},
                )
            raw_text = output_path.read_text(encoding="utf-8")
            return ModelResponse(
                raw_text=raw_text,
                raw_envelope=envelope,
                request_metadata={"command": command},
                response_headers={},
                status_code=0,
            )


def make_client(model: dict[str, Any], ledger: RateLedger) -> HTTPChatClient | CodexClient:
    if model["client"] == "codex":
        return CodexClient(model, ledger)
    if model["client"] in {"gemini", "mistral", "openrouter", "lmstudio"}:
        return HTTPChatClient(model, ledger)
    raise ValueError(f"Unknown client {model['client']!r}")


def repair_prompt(original: str, raw_response: str, errors: list[str]) -> str:
    return (
        original.rstrip()
        + "\n\nYour previous response did not satisfy the fixed output contract. "
        + "Correct only its format and contract violations; do not change the task or infer a desired conclusion.\n"
        + "<validation_errors>\n"
        + "\n".join(errors)
        + "\n</validation_errors>\n<previous_response>\n"
        + raw_response[:30000]
        + "\n</previous_response>\nReturn only the corrected JSON object.\n"
    )
