"""Tests de l'instantané quotas envoyé à brainbot."""

from bot import quotas_snapshot


def test_snapshot():
    snap = quotas_snapshot(1, 2, 1)
    assert snap["monde"] == {"done": 1, "target": 1}
    assert snap["local"] == {"done": 2, "target": 3}
    assert snap["faits_divers"] == 1
    assert snap["total"] == {"done": 3, "target": 4}


def test_snapshot_defaut():
    snap = quotas_snapshot(0, 0)
    assert snap["faits_divers"] == 0
