from __future__ import annotations

from datetime import date

import pytest

from samples.licence_guard.guard import (
    DatedViolation,
    LoadGuard,
    SourceNotLoadableError,
)


def _sample_guard() -> LoadGuard:
    sources = {
        "data/open_land_values.csv": {
            "name": "open-land-values",
            "status": "accepted",
            "commercial_use": "permitted",
            "reaches_product": True,
        },
        "data/osm_postcodes.geojson": {
            "name": "osm-postcodes",
            "status": "accepted",
            "commercial_use": "permitted_share_alike",
            "reaches_product": True,
        },
        "data/academic_benchmark.csv": {
            "name": "academic-benchmark",
            "status": "accepted",
            "commercial_use": "non_commercial",
            "reaches_product": True,
        },
        "data/unclear_table.csv": {
            "name": "unclear-table",
            "status": "quarantined",
            "commercial_use": "unclear",
            "reaches_product": True,
        },
    }
    violations = {
        # Even if someone attaches an override to a non-commercial source, it must be ignored.
        "academic-benchmark": DatedViolation(owner="eng-lead", deadline="2026-12-31"),
        "unclear-table": DatedViolation(owner="eng-lead", deadline="2026-06-30"),
    }
    return LoadGuard(sources=sources, violations=violations)


def test_accepted_shippable_sources_load_cleanly() -> None:
    guard = _sample_guard()
    guard.require("data/open_land_values.csv", today=date(2026, 5, 1))
    guard.require("./data/osm_postcodes.geojson", today=date(2026, 5, 1))
    assert guard.refusals == ()


def test_prohibited_source_is_refused_permanently_despite_violation_and_path_variants() -> None:
    guard = _sample_guard()
    for variant in (
        "data/academic_benchmark.csv",
        "data/./academic_benchmark.csv",
        "data//academic_benchmark.csv",
        "data/sub/../academic_benchmark.csv",
    ):
        with pytest.raises(SourceNotLoadableError, match="prohibited"):
            guard.require(variant, today=date(2026, 5, 1))
    assert len(guard.refusals) == 1
    assert guard.refusals[0].source_name == "academic-benchmark"


def test_unregistered_and_traversal_paths_fail_closed_by_default() -> None:
    guard = _sample_guard()
    refusal = guard.check("data/unregistered_file.csv", today=date(2026, 5, 1))
    assert refusal is not None
    assert refusal.status == "unregistered"

    escape = guard.check("../outside_repo.csv", today=date(2026, 5, 1))
    assert escape is not None
    assert escape.status == "invalid_path"


def test_quarantined_source_allowed_before_deadline_and_refused_after() -> None:
    guard = _sample_guard()
    assert guard.check("data/unclear_table.csv", today=date(2026, 6, 30)) is None

    refusal = guard.check("data/unclear_table.csv", today=date(2026, 7, 1))
    assert refusal is not None
    assert "expired on 2026-06-30" in refusal.reason
    assert refusal.reaches_product is True
    assert len(guard.refusals) == 1


def test_blank_owner_and_unparseable_deadline_report_distinct_reasons() -> None:
    sources = {
        "data/unclear.csv": {
            "name": "unclear",
            "status": "quarantined",
            "commercial_use": "unclear",
        }
    }
    blank_owner_guard = LoadGuard(
        sources=sources,
        violations={"unclear": DatedViolation(owner="   ", deadline="2099-12-31")},
    )
    blank_refusal = blank_owner_guard.check("data/unclear.csv", today=date(2026, 5, 1))
    assert blank_refusal is not None
    assert blank_refusal.reason == "dated violation has no owner"

    bad_date_guard = LoadGuard(
        sources=sources,
        violations={"unclear": DatedViolation(owner="eng-lead", deadline="not-a-date")},
    )
    bad_date_refusal = bad_date_guard.check("data/unclear.csv", today=date(2026, 5, 1))
    assert bad_date_refusal is not None
    assert "unparseable deadline" in bad_date_refusal.reason


def test_duplicate_normalized_registry_keys_raise() -> None:
    with pytest.raises(ValueError, match="Duplicate normalized source path"):
        LoadGuard(
            sources={
                "data/a.csv": {"name": "a", "status": "accepted", "commercial_use": "permitted"},
                "./data//a.csv": {"name": "a2", "status": "accepted", "commercial_use": "permitted"},
            }
        )
