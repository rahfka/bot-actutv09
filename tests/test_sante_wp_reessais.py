"""Contrôle de santé WordPress : réessais sur erreurs transitoires (20/12)."""
import os

os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

import bot


class _Resp:
    def __init__(self, status_code):
        self.status_code = status_code


def _sans_delai(monkeypatch):
    monkeypatch.setattr(bot.time, "sleep", lambda s: None)


def test_succes_apres_echecs_transitoires(monkeypatch):
    _sans_delai(monkeypatch)
    appels = {"n": 0}

    def get(url, headers=None, timeout=None):
        appels["n"] += 1
        if appels["n"] < 3:
            raise ConnectionError("timeout")
        return _Resp(200)

    monkeypatch.setattr(bot.requests, "get", get)
    ok, msg = bot.check_wp_api_health()
    assert ok and msg == "ok" and appels["n"] == 3


def test_abandon_apres_sept_echecs(monkeypatch):
    _sans_delai(monkeypatch)
    appels = {"n": 0}

    def get(url, headers=None, timeout=None):
        appels["n"] += 1
        raise ConnectionError("timeout")

    monkeypatch.setattr(bot.requests, "get", get)
    ok, msg = bot.check_wp_api_health()
    assert not ok and appels["n"] == 7 and "erreur_reseau" in msg


def test_erreur_4xx_sans_reessai(monkeypatch):
    _sans_delai(monkeypatch)
    appels = {"n": 0}

    def get(url, headers=None, timeout=None):
        appels["n"] += 1
        return _Resp(404)

    monkeypatch.setattr(bot.requests, "get", get)
    ok, msg = bot.check_wp_api_health()
    assert not ok and msg == "http_404" and appels["n"] == 1


def test_erreur_5xx_reessayee(monkeypatch):
    _sans_delai(monkeypatch)
    appels = {"n": 0}

    def get(url, headers=None, timeout=None):
        appels["n"] += 1
        return _Resp(503 if appels["n"] == 1 else 200)

    monkeypatch.setattr(bot.requests, "get", get)
    ok, _ = bot.check_wp_api_health()
    assert ok and appels["n"] == 2


def test_fenetre_longue_par_defaut(monkeypatch):
    """Fenêtre ~6 min : 7 tentatives, attentes 5/10/20/40/80/120."""
    calls = {"n": 0}
    waits = []

    def fake_get(*a, **k):
        calls["n"] += 1
        raise bot.requests.ConnectionError("connect timeout")

    monkeypatch.setattr(bot.requests, "get", fake_get)
    monkeypatch.setattr(bot.time, "sleep", waits.append)
    ok, detail = bot.check_wp_api_health()
    assert ok is False
    assert calls["n"] == 7
    assert waits == [5, 10, 20, 40, 80, 120]
