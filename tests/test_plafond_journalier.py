"""Plafond dur 4 articles/jour dont Monde max 1 (décision 24/12/2026)."""

import bot


class FakeRes:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def _mock_wp(monkeypatch, posts, categories=None, posts_status=200):
    if categories is None:
        categories = [
            {"id": 13, "name": "Monde"},
            {"id": 4, "name": "Faits divers"},
            {"id": 654, "name": "Ariège"},
            {"id": 5, "name": "Société"},
        ]

    def fake_get(url, **kwargs):
        if url.endswith("/categories"):
            return FakeRes(200, categories)
        return FakeRes(posts_status, posts)

    monkeypatch.setattr(bot.requests, "get", fake_get)


def test_compteur_wp_repartit_monde_et_autres(monkeypatch):
    _mock_wp(monkeypatch, [
        {"id": 1, "categories": [13]},
        {"id": 2, "categories": [654, 4]},
        {"id": 3, "categories": [5]},
    ])
    assert bot.count_today_publications("2026-12-23T23:00:00+00:00") == {
        "total": 3, "monde": 1, "non_monde": 2, "faits_divers": 1,
    }


def test_compteur_wp_illisible_fail_closed(monkeypatch):
    _mock_wp(monkeypatch, [], posts_status=500)
    assert bot.count_today_publications("2026-12-23T23:00:00+00:00") is None
    assert bot.publication_autorisee(None, is_monde=False) is False
    assert bot.publication_autorisee(None, is_monde=True) is False


def test_compteur_wp_sans_categorie_monde_fail_closed(monkeypatch):
    _mock_wp(monkeypatch, [], categories=[{"id": 4, "name": "Faits divers"}])
    assert bot.count_today_publications("2026-12-23T23:00:00+00:00") is None


def test_compteur_wp_reponse_malformee_fail_closed(monkeypatch):
    _mock_wp(monkeypatch, [{"id": 1}])
    assert bot.count_today_publications("2026-12-23T23:00:00+00:00") is None


def test_plafond_dur_4_dont_monde_1():
    # 3 autres publiés : seul Monde peut encore passer (4e place).
    counts = {"total": 3, "monde": 0, "non_monde": 3}
    assert bot.publication_autorisee(counts, is_monde=True) is True
    assert bot.publication_autorisee(counts, is_monde=False) is False
    # Monde déjà publié : seul un non-Monde peut passer, dans la limite 3.
    counts = {"total": 3, "monde": 1, "non_monde": 2}
    assert bot.publication_autorisee(counts, is_monde=True) is False
    assert bot.publication_autorisee(counts, is_monde=False) is True
    # Plafond atteint : rien ne passe, Faits divers inclus.
    counts = {"total": 4, "monde": 1, "non_monde": 3}
    assert bot.publication_autorisee(counts, is_monde=True) is False
    assert bot.publication_autorisee(counts, is_monde=False) is False


def test_etalement_borne_le_total_du_run():
    # 7h : 1 article max cumulé, Faits divers inclus.
    assert bot.budget_publication_run(7, total_publies=0)["total_max"] == 1
    assert bot.budget_publication_run(7, total_publies=1)["total_max"] == 0
    # 12h : 2 cumulés ; 15h : 3 ; le soir rattrapage jusqu'au plafond 4.
    assert bot.budget_publication_run(12, total_publies=1)["total_max"] == 1
    assert bot.budget_publication_run(15, total_publies=2)["total_max"] == 1
    assert bot.budget_publication_run(21, total_publies=1)["total_max"] == 3
    assert bot.budget_publication_run(21, total_publies=4)["total_max"] == 0
