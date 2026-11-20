"""MTD-06: apply + CAS."""
import dataclasses

import pytest

from constraints_engine.replacement_apply import ConflictError, InMemoryPlanRepository, apply_preview
from constraints_engine.replacement_models import PlanStatus, compute_data_hash
from constraints_engine.replacement_service import preview_replacement
from tests.constraint_engine.test_replacement_contract import make_snapshot, request_for


def setup():
    snap = make_snapshot()
    repo = InMemoryPlanRepository(snap)
    return snap, repo, preview_replacement(snap, request_for(snap))


def test_apply_updates_baseline_and_bumps_revision():
    snap, repo, pv = setup()
    new = apply_preview(pv, snap.revision, repo)
    assert new.revision == snap.revision + 1
    assert {c for c, _ in repo.get("p").baseline_assignment} == {"M", "B"}


def test_stale_revision_conflicts_without_change():
    snap, repo, pv = setup()
    apply_preview(pv, snap.revision, repo)
    with pytest.raises(ConflictError) as e:
        apply_preview(pv, snap.revision, repo)  # lần 2: repo đã revision+1
    assert e.value.code == "STALE_BASELINE_REVISION"
    assert repo.get("p").revision == snap.revision + 1


def test_pin_change_makes_preview_stale():
    snap, repo, pv = setup()
    changed = dataclasses.replace(snap, pins={"M": 0})  # cùng revision, dữ liệu đổi
    repo.compare_and_swap("p", snap.revision, changed)
    with pytest.raises(ConflictError) as e:
        apply_preview(pv, snap.revision, repo)
    assert e.value.code == "STALE_DATA_HASH"
    assert repo.get("p") == changed


def test_wrong_expected_revision_rejected():
    snap, repo, pv = setup()
    with pytest.raises(ConflictError) as e:
        apply_preview(pv, 99, repo)
    assert e.value.code == "STALE_EXPECTED_REVISION"


def test_non_verified_preview_cannot_apply():
    snap, repo, _ = setup()
    bad = preview_replacement(snap, request_for(snap, expected_baseline_revision=1))
    assert bad.status is PlanStatus.INVALID_REQUEST
    with pytest.raises(ConflictError):
        apply_preview(bad, snap.revision, repo)
    assert repo.get("p") is snap
