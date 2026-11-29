from __future__ import annotations

import pytest

from samples.row_access_guard.guard import (
    CONFORMAL_CALIBRATION,
    ENCODER_VOCABULARY_AND_RANGES,
    FINAL_SCORING,
    HYPERPARAMETER_SELECTION,
    MODEL_FIT,
    OUTCOME_PRIOR_COMPILATION,
    WIRING_PARITY,
    ComparisonMismatch,
    EvaluationOnlyColumnError,
    MaterializedRows,
    PurposeNotPermitted,
    RoleMaterializationError,
    RoleRows,
    assert_disjoint_roles,
    assert_same_evaluation_rows,
)

DATASET_SHA = "sha256-toy-dataset-v1"


def _make_role(role: str, ids: list[str], *, dataset_sha: str = DATASET_SHA) -> RoleRows:
    records = [{"living_area": 65.0 + i, "price": 250000.0 + i * 1000} for i in range(len(ids))]
    return RoleRows(role=role, records=records, row_ids=ids, dataset_sha256=dataset_sha)


def test_role_rows_exposes_no_blind_records_shortcut() -> None:
    train = _make_role("train", ["r1", "r2"])
    assert not hasattr(train, "records")
    assert not hasattr(train, "frame")


def test_role_rows_records_are_immutable_and_isolated_from_input_mutation() -> None:
    source_rows = [{"living_area": 70.0, "price": 300000.0, "tags": ["altbau"]}]
    train = RoleRows(role="train", records=source_rows, row_ids=["r1"], dataset_sha256=DATASET_SHA)

    # Mutating caller input after construction cannot alter RoleRows.
    source_rows[0]["price"] = 1.0
    source_rows[0]["tags"].append("mutated")

    mat = train.for_purpose(MODEL_FIT)
    assert mat.records[0]["price"] == 300000.0
    assert mat.records[0]["tags"] == ("altbau",)

    # Unwrapped records refuse in-place mutation.
    with pytest.raises(TypeError):
        mat.records[0]["price"] = 0.0  # type: ignore[index]


@pytest.mark.parametrize(
    ("role", "purpose"),
    [
        ("train", MODEL_FIT),
        ("train", ENCODER_VOCABULARY_AND_RANGES),
        ("train", OUTCOME_PRIOR_COMPILATION),
        ("train", HYPERPARAMETER_SELECTION),
        ("validation", HYPERPARAMETER_SELECTION),
        ("calibration", CONFORMAL_CALIBRATION),
        ("evaluation", FINAL_SCORING),
        ("evaluation", WIRING_PARITY),
    ],
)
def test_whitelisted_role_purpose_pairs_succeed(role: str, purpose: str) -> None:
    rows = _make_role(role, ["r1", "r2"])
    mat = rows.for_purpose(purpose)
    assert mat.role == role
    assert mat.purpose == purpose
    assert len(mat) == 2
    assert len(mat.records) == 2


@pytest.mark.parametrize(
    ("role", "purpose"),
    [
        ("evaluation", MODEL_FIT),
        ("evaluation", ENCODER_VOCABULARY_AND_RANGES),
        ("evaluation", OUTCOME_PRIOR_COMPILATION),
        ("evaluation", HYPERPARAMETER_SELECTION),
        ("evaluation", CONFORMAL_CALIBRATION),
        ("calibration", MODEL_FIT),
        ("calibration", FINAL_SCORING),
        ("validation", CONFORMAL_CALIBRATION),
        ("train", FINAL_SCORING),
        ("train", CONFORMAL_CALIBRATION),
        ("train", "undeclared_purpose"),
    ],
)
def test_non_whitelisted_role_purpose_pairs_fail_closed(role: str, purpose: str) -> None:
    rows = _make_role(role, ["r1"])
    with pytest.raises(PurposeNotPermitted):
        rows.for_purpose(purpose)


def test_evaluation_only_column_refused_in_role_rows() -> None:
    with pytest.raises(EvaluationOnlyColumnError):
        RoleRows(
            role="train",
            records=[{"living_area": 70.0, "noise_free_log_price_per_m2": 8.4}],
            row_ids=["r1"],
            dataset_sha256=DATASET_SHA,
        )


def test_blank_dataset_sha_or_row_id_refused() -> None:
    with pytest.raises(RoleMaterializationError):
        _make_role("train", ["r1"], dataset_sha="   ")
    with pytest.raises(RoleMaterializationError):
        _make_role("train", ["r1", "   "])


def test_disjoint_roles_pass_and_overlapping_roles_fail() -> None:
    valid_roles = {
        "train": _make_role("train", ["r1", "r2"]),
        "validation": _make_role("validation", ["r3"]),
        "calibration": _make_role("calibration", ["r4"]),
        "evaluation": _make_role("evaluation", ["r5"]),
    }
    assert_disjoint_roles(valid_roles)

    overlapping = {
        "train": _make_role("train", ["r1", "r2"]),
        "evaluation": _make_role("evaluation", ["r2", "r3"]),
    }
    with pytest.raises(RoleMaterializationError):
        assert_disjoint_roles(overlapping)


def test_candidate_incumbent_comparison_enforces_role_purpose_nonempty_order_and_dataset() -> None:
    eval_a = _make_role("evaluation", ["e1", "e2"]).for_purpose(FINAL_SCORING)
    eval_same = _make_role("evaluation", ["e1", "e2"]).for_purpose(FINAL_SCORING)
    eval_reordered = _make_role("evaluation", ["e2", "e1"]).for_purpose(FINAL_SCORING)
    eval_other_ds = _make_role("evaluation", ["e1", "e2"], dataset_sha="sha256-other").for_purpose(FINAL_SCORING)
    eval_parity = _make_role("evaluation", ["e1", "e2"]).for_purpose(WIRING_PARITY)
    eval_empty = _make_role("evaluation", []).for_purpose(FINAL_SCORING)
    forged_train = MaterializedRows(
        role="train",
        purpose=FINAL_SCORING,
        row_ids=("e1", "e2"),
        dataset_sha256=DATASET_SHA,
        role_membership_sha256="x",
        records=(),
    )

    assert_same_evaluation_rows(eval_a, eval_same)

    with pytest.raises(ComparisonMismatch):
        assert_same_evaluation_rows(eval_a, eval_reordered)
    with pytest.raises(ComparisonMismatch):
        assert_same_evaluation_rows(eval_a, eval_other_ds)
    with pytest.raises(ComparisonMismatch):
        assert_same_evaluation_rows(eval_a, eval_parity)
    with pytest.raises(ComparisonMismatch):
        assert_same_evaluation_rows(eval_empty, eval_empty)
    with pytest.raises(ComparisonMismatch):
        assert_same_evaluation_rows(forged_train, eval_a)
