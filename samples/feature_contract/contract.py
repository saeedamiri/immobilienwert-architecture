"""Neutral cross-layer feature contract for training and serving parity.

Standalone architectural sample demonstrating:
- single-source canonical vocabulary normalization (unknown labels -> "unknown"),
- preserving missing optional booleans and numerics as None rather than coercing to defaults,
- alias resolution performed once at the contract boundary,
- strict training-vs-serving encoding parity verification (NaN, missing keys, bool vs float).
"""

from __future__ import annotations

import math
from typing import Any, Mapping

ENCODER_VERSION = "canonical-sample-v1"

PROPERTY_SUBTYPE_ALIASES: dict[str, str] = {
    "etw": "etw",
    "eigentumswohnung": "etw",
    "wohnung": "etw",
    "apartment": "etw",
    "efh": "efh",
    "einfamilienhaus": "efh",
    "dhh": "doppelhaushaelfte",
    "doppelhaushaelfte": "doppelhaushaelfte",
    "doppelhaushälfte": "doppelhaushaelfte",
    "reihenhaus": "reihenhaus",
}

CONDITION_ALIASES: dict[str, str] = {
    "neuwertig": "neuwertig",
    "modernisiert": "modernisiert",
    "gepflegt": "gepflegt",
    "renovierungsbeduerftig": "renovierungsbeduerftig",
    "renovierungsbedürftig": "renovierungsbeduerftig",
    "not_stated": "not_stated",
}

BUILDING_POSITION_ALIASES: dict[str, str] = {
    "vorderhaus": "vorderhaus",
    "hinterhaus": "hinterhaus",
    "seitenfluegel": "seitenfluegel",
    "seitenflügel": "seitenfluegel",
    "gartenhaus": "gartenhaus",
    "not_stated": "not_stated",
}

BOOLEAN_ATTRIBUTES: tuple[str, ...] = ("has_lift", "has_balcony", "has_parking")
_MISSING = object()


def _is_nan(value: Any) -> bool:
    return isinstance(value, float) and math.isnan(value)


def _clean_text(value: Any) -> str:
    if value is None or _is_nan(value):
        return ""
    return " ".join(str(value).strip().lower().split())


def normalize_property_subtype(value: Any) -> str:
    """Map known aliases to canonical subtypes; unknown values become 'unknown'."""
    cleaned = _clean_text(value)
    if not cleaned:
        return "not_stated"
    return PROPERTY_SUBTYPE_ALIASES.get(cleaned, "unknown")


def normalize_categorical(value: Any, aliases: Mapping[str, str]) -> str:
    """Fail closed on unseen categories: never snap to a priced known category."""
    cleaned = _clean_text(value)
    if not cleaned:
        return "not_stated"
    return aliases.get(cleaned, "unknown")


def normalize_optional_float(value: Any, *, field_name: str) -> float | None:
    """Parse finite float or None; reject booleans and non-finite infinities."""
    if value is None or _is_nan(value):
        return None
    if isinstance(value, bool):
        raise ValueError(f"{field_name} cannot be a boolean: {value!r}")
    if isinstance(value, str):
        cleaned = _clean_text(value)
        if cleaned in ("", "none", "null", "nan"):
            return None
        parsed = float(cleaned)
    elif isinstance(value, (int, float)):
        parsed = float(value)
    else:
        raise ValueError(f"Unsupported numeric value for {field_name}: {value!r}")
    if not math.isfinite(parsed):
        raise ValueError(f"{field_name} must be finite, got {value!r}")
    return parsed


def normalize_optional_int(value: Any, *, field_name: str) -> int | None:
    """Parse exact integer (including '1968.0') or None; reject bools and fractional values."""
    parsed = normalize_optional_float(value, field_name=field_name)
    if parsed is None:
        return None
    if not parsed.is_integer():
        raise ValueError(f"{field_name} must be an integer, got {value!r}")
    return int(parsed)


def normalize_optional_bool(value: Any) -> float | None:
    """Encode True/False as 1.0/0.0 and keep missing values as None (never False)."""
    if value is None or _is_nan(value):
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"Invalid non-finite boolean value: {value!r}")
        if value in (0, 1):
            return float(value)
        raise ValueError(f"Invalid numeric boolean value: {value!r}")
    cleaned = _clean_text(value)
    if cleaned in ("", "none", "null", "nan"):
        return None
    if cleaned in ("true", "yes", "1"):
        return 1.0
    if cleaned in ("false", "no", "0"):
        return 0.0
    raise ValueError(f"Unrecognized boolean value: {value!r}")


def normalize_record(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Produce a canonical feature dictionary shared by training and serving."""
    # Resolve source alias once: offline datasets may carry `position`, API carries `building_position`.
    raw_position = raw.get("building_position")
    if _clean_text(raw_position) == "" and "position" in raw:
        raw_position = raw.get("position")

    encoded: dict[str, Any] = {
        "encoder_version": ENCODER_VERSION,
        "living_area": normalize_optional_float(raw.get("living_area"), field_name="living_area"),
        "year_built": normalize_optional_int(raw.get("year_built"), field_name="year_built"),
        "property_subtype": normalize_property_subtype(raw.get("property_subtype")),
        "condition": normalize_categorical(raw.get("condition"), CONDITION_ALIASES),
        "building_position": normalize_categorical(raw_position, BUILDING_POSITION_ALIASES),
    }
    for field in BOOLEAN_ATTRIBUTES:
        encoded[field] = normalize_optional_bool(raw.get(field))
    return encoded


def _values_equal(left: Any, right: Any) -> bool:
    if left is _MISSING or right is _MISSING:
        return left is right
    if _is_nan(left) and _is_nan(right):
        return True
    if isinstance(left, bool) != isinstance(right, bool):
        return False
    return bool(left == right)


def compare_training_serving_parity(
    training_encoded: Mapping[str, Any],
    serving_encoded: Mapping[str, Any],
) -> dict[str, tuple[Any, Any]]:
    """Return every field whose training and serving encoded values or presence differ."""
    keys = sorted(set(training_encoded.keys()) | set(serving_encoded.keys()))
    diffs: dict[str, tuple[Any, Any]] = {}
    for key in keys:
        left = training_encoded.get(key, _MISSING)
        right = serving_encoded.get(key, _MISSING)
        if not _values_equal(left, right):
            diffs[key] = (
                "<missing>" if left is _MISSING else left,
                "<missing>" if right is _MISSING else right,
            )
    return diffs
