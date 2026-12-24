"""Tests des fenêtres de publication, des quotas, de SureRank et d'IndexNow.

Aucun appel réseau réel : requests est remplacé par de faux objets.
"""

import os
from datetime import datetime

import bot


# ---------------------------------------------------------------- créneaux

def test_slot_for_paris_hour_fenetres():
    assert bot.slot_for_paris_hour(6) is None
    assert bot.slot_for_paris_hour(7) == "11h"
    assert bot.slot_for_paris_hour(11) == "11h"
    assert bot.slot_for_paris_hour(13) == "11h"
    assert bot.slot_for_paris_hour(14) == "16h"
    assert bot.slot_for_paris_hour(16) == "16h"
    assert bot.slot_for_paris_hour(21) == "16h"
    assert bot.slot_for_paris_hour(22) is None
    assert bot.slot_for_paris_hour(0) is None


def test_detect_active_slot_run_decale_rattrape():
    # Un run GitHub décalé à 7h13 (cas réel du 15/12) doit rattraper le 11h.
    now = datetime(2026, 12, 15, 7, 13, tzinfo=bot.PARIS_TZ)
    assert bot.detect_active_slot(now=now) == "11h"
    # Un run décalé à 18h30 rattrape le 16h.
    now = datetime(2026, 12, 15, 18, 30, tzinfo=bot.PARIS_TZ)
    assert bot.detect_active_slot(now=now) == "16h"
    # La nuit, rien.
    now = datetime(2026, 12, 15, 3, 0, tzinfo=bot.PARIS_TZ)
    assert bot.detect_active_slot(now=now) is None


def test_detect_active_slot_forcage(monkeypatch):
    monkeypatch.setattr(bot, "FORCED_SLOT", "16h")
    now = datetime(2026, 12, 15, 9, 0, tzinfo=bot.PARIS_TZ)
    assert bot.detect_active_slot(now=now) == "16h"


# ------------------------------------------------------------------ quotas

def test_paris_day_bounds_hiver_et_ete():
    # Hiver (UTC+1) : minuit Paris = 23h UTC la veille ; 14h Paris = 13h UTC.
    start, afternoon = bot.paris_day_bounds_utc(
        datetime(2026, 12, 15, 18, 0, tzinfo=bot.PARIS_TZ)
    )
    assert start == "2026-12-14T23:00:00+00:00"
    assert afternoon == "2026-12-15T13:00:00+00:00"
    # Été (UTC+2) : minuit Paris = 22h UTC la veille ; 14h Paris = 12h UTC.
    start, afternoon = bot.paris_day_bounds_utc(
        datetime(2026, 7, 15, 18, 0, tzinfo=bot.PARIS_TZ)
    )
    assert start == "2026-07-14T22:00:00+00:00"
    assert afternoon == "2026-07-15T12:00:00+00:00"


def test_daily_quota_remaining_debut_de_journee():
    # Rien publié : 1 Monde + 3 locaux restent à faire.
    assert bot.daily_quota_remaining(0, 0) == {
        "monde": True,
        "local_restant": 3,
        "faits_divers": True,
        "total_restant": 4,
    }


def test_daily_quota_remaining_monde_deja_publie():
    assert bot.daily_quota_remaining(1, 2) == {
        "monde": False,
        "local_restant": 1,
        "faits_divers": True,
        "total_restant": 1,
    }


def test_daily_quota_remaining_plafond_dur_fd_non_exempte():
    # 1 Monde + 3 autres = plafond dur 4 : même un fait divers est refusé.
    assert bot.daily_quota_remaining(1, 3) == {
        "monde": False,
        "local_restant": 0,
        "faits_divers": False,
        "total_restant": 0,
    }
    # 3 autres sans Monde : il ne reste que la place Monde.
    assert bot.daily_quota_remaining(0, 3)["local_restant"] == 0
    assert bot.daily_quota_remaining(0, 3)["monde"] is True
    # Au-delà du plafond (ancien rythme) : jamais négatif, rien ne passe.
    assert bot.daily_quota_remaining(1, 14)["total_restant"] == 0
    assert bot.daily_quota_remaining(1, 14)["faits_divers"] is False


# ----------------------------------------------------------------- SureRank

def test_build_surerank_meta():
    meta = bot.build_surerank_meta("Titre SEO Ariège", "Description SEO de l'article.")
    assert meta == {
        "page_title": "Titre SEO Ariège",
        "page_description": "Description SEO de l'article.",
    }


def test_build_surerank_meta_tronque_aux_limites():
    meta = bot.build_surerank_meta("T" * 200, "D" * 400)
    assert len(meta["page_title"]) <= bot.MAX_TITLE_LEN
    assert len(meta["page_description"]) <= bot.MAX_META_LEN


def test_write_surerank_meta_fusionne(monkeypatch):
    posted = {}

    def fake_post(url, **kwargs):
        posted.update(kwargs.get("json", {}))
        return _FakeResponse(200, json_data={"success": True})

    def fake_get(url, **kwargs):
        return _FakeResponse(
            200,
            json_data={"data": {"page_title": "Mon titre", "page_description": "Ma description"}},
        )

    monkeypatch.setattr(bot.requests, "get", fake_get)
    monkeypatch.setattr(bot.requests, "post", fake_post)
    assert bot.write_surerank_meta(42, "Mon titre", "Ma description") is True
    # Route officielle : post_id + metaData, confirmation par relecture.
    assert posted["post_id"] == 42
    assert posted["metaData"]["page_title"] == "Mon titre"
    assert posted["metaData"]["page_description"] == "Ma description"


def test_write_surerank_meta_refusee_ne_bloque_pas(monkeypatch):
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: _FakeResponse(200, json_data={"meta": {}}))
    monkeypatch.setattr(bot.requests, "post", lambda *a, **k: _FakeResponse(400))
    assert bot.write_surerank_meta(42, "Mon titre", "Ma description") is False


def test_detecteur_juge_contre_le_sujet_pas_la_requete_stockee():
    src = open(os.path.join(os.path.dirname(__file__), "..", "bot.py"), encoding="utf-8").read()
    bloc = src[src.index("def backfill_offtopic_images"):src.index("_UNSPLASH_QUOTA =")]
    assert "_english_queries_for" in bloc
    assert "photo_query:" not in bloc


def test_groq_budget_sortie():
    src = open(os.path.join(os.path.dirname(__file__), "..", "bot.py"), encoding="utf-8").read()
    assert '"max_tokens"] = 8192' in src
    assert '"reasoning_effort"] = "low"' in src


# ------------------------------------------------------------- API WordPress

class _FakeResponse:
    def __init__(self, status_code=200, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data
        self.text = text

    def json(self):
        return self._json


def test_check_wp_api_health_ok(monkeypatch):
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: _FakeResponse(200))
    ok, detail = bot.check_wp_api_health()
    assert ok is True
    assert detail == "ok"


def test_check_wp_api_health_500(monkeypatch):
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: _FakeResponse(500))
    ok, detail = bot.check_wp_api_health()
    assert ok is False
    assert detail == "http_500"


def test_count_posts_since_ok(monkeypatch):
    monkeypatch.setattr(
        bot.requests, "get", lambda *a, **k: _FakeResponse(200, json_data=[{"id": 1}, {"id": 2}])
    )
    assert bot.count_posts_since("2026-12-15T00:00:00+00:00") == 2


def test_count_posts_since_api_en_panne_renvoie_none(monkeypatch):
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: _FakeResponse(500))
    assert bot.count_posts_since("2026-12-15T00:00:00+00:00") is None


# ---------------------------------------------------------------- IndexNow

def test_indexnow_sans_cle(monkeypatch):
    monkeypatch.setattr(bot, "INDEXNOW_KEY", "")
    monkeypatch.setattr(bot, "request_key_from_orchestrator", lambda provider, fallback="": "")
    ok, reason = bot.notify_indexnow("https://example.test/article/")
    assert ok is False
    assert reason == "cle_absente"


def test_indexnow_fichier_cle_introuvable(monkeypatch):
    monkeypatch.setattr(bot, "INDEXNOW_KEY", "abc123")
    monkeypatch.setattr(bot, "INDEXNOW_KEY_LOCATION", "")
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: _FakeResponse(404, text="Not Found"))
    ok, reason = bot.notify_indexnow("https://example.test/article/")
    assert ok is False
    assert reason == "fichier_cle_introuvable"


def test_indexnow_ok(monkeypatch):
    monkeypatch.setattr(bot, "INDEXNOW_KEY", "abc123")
    monkeypatch.setattr(bot, "INDEXNOW_KEY_LOCATION", "")
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: _FakeResponse(200, text="abc123"))
    monkeypatch.setattr(bot.requests, "post", lambda *a, **k: _FakeResponse(202))
    ok, reason = bot.notify_indexnow("https://example.test/article/")
    assert ok is True
    assert reason == "ok"


def test_indexnow_http_403(monkeypatch):
    monkeypatch.setattr(bot, "INDEXNOW_KEY", "abc123")
    monkeypatch.setattr(bot, "INDEXNOW_KEY_LOCATION", "")
    monkeypatch.setattr(bot.requests, "get", lambda *a, **k: _FakeResponse(200, text="abc123"))
    monkeypatch.setattr(bot.requests, "post", lambda *a, **k: _FakeResponse(403, text="Forbidden"))
    ok, reason = bot.notify_indexnow("https://example.test/article/")
    assert ok is False
    assert reason == "http_403"
