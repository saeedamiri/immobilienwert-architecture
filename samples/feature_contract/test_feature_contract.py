from __future__ import annotations

import pytest

from samples.feature_contract.contract import (
    compare_training_serving_parity,
    normalize_record,
)


def test_unknown_categories_fail_closed_to_unknown() -> None:
    encoded = normalize_record(
        {
            "living_area": 72.0,
            "year_built": 1910,
            "property_subtype": "houseboat",
            "condition": "mint_luxury_custom",
            "building_position": "penthouse_annex",
        }
    )
    assert encoded["property_subtype"] == "unknown"
    assert encoded["condition"] == "unknown"
    assert encoded["building_position"] == "unknown"


def test_missing_booleans_and_nan_categoricals_stay_missing_or_not_stated() -> None:
    encoded = normalize_record(
        {
            "living_area": float("nan"),
            "year_built": "",
            "condition": float("nan"),
            "building_position": float("nan"),
            "has_lift": None,
            "has_balcony": False,
            "has_parking": True,
        }
    )
    assert encoded["living_area"] is None
    assert encoded["year_built"] is None
    assert encoded["condition"] == "not_stated"
    assert encoded["building_position"] == "not_stated"
    assert encoded["has_lift"] is None
    assert encoded["has_balcony"] == 0.0
    assert encoded["has_parking"] == 1.0


def test_training_dataset_alias_umlauts_and_serving_payload_achieve_exact_parity() -> None:
    training_row = {
        "living_area": "84.5",
        "year_built": "1968.0",
        "property_subtype": "Eigentumswohnung",
        "condition": "Renovierungsbedürftig",
        "building_position": "",
        "position": "Seitenflügel",
        "has_lift": "true",
        "has_balcony": "0",
        "has_parking": "",
    }
    serving_request = {
        "living_area": 84.5,
        "year_built": 1968,
        "property_subtype": "apartment",
        "condition": "renovierungsbeduerftig",
        "building_position": "seitenfluegel",
        "has_lift": True,
        "has_balcony": False,
        "has_parking": None,
    }

    train_encoded = normalize_record(training_row)
    serve_encoded = normalize_record(serving_request)
    assert compare_training_serving_parity(train_encoded, serve_encoded) == {}


def test_parity_check_handles_nan_missing_keys_and_bool_float_type_drift() -> None:
    assert compare_training_serving_parity({"x": float("nan")}, {"x": float("nan")}) == {}
    assert compare_training_serving_parity({"x": None}, {}) == {"x": (None, "<missing>")}
    assert compare_training_serving_parity({"has_balcony": 0.0}, {"has_balcony": False}) == {
        "has_balcony": (0.0, False)
    }


def test_parity_check_detects_silent_defaulting_drift() -> None:
    train_encoded = normalize_record({"living_area": 60.0, "condition": None})
    drifted_serving = dict(train_encoded, condition="gepflegt")
    diffs = compare_training_serving_parity(train_encoded, drifted_serving)
    assert diffs == {"condition": ("not_stated", "gepflegt")}


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"has_lift": "maybe"},
        {"living_area": True},
        {"living_area": float("inf")},
        {"year_built": False},
        {"year_built": 1968.5},
    ],
)
def test_invalid_typed_inputs_raise(bad_payload: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        normalize_record(bad_payload)
