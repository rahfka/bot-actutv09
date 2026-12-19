import importlib.util, os, sys, types
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")
spec = importlib.util.spec_from_file_location("actu_bot_llm", os.path.join(os.path.dirname(__file__), "..", "bot.py"))
bot = importlib.util.module_from_spec(spec)
sys.modules.setdefault("feedparser", types.ModuleType("feedparser"))
spec.loader.exec_module(bot)


class _Resp:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_groq_n_utilise_plus_les_modeles_retires(monkeypatch):
    """llama-3.1-8b-instant et llama-3.3-70b-versatile : retirés du free
    tier Groq le 16/08/2026 (404 constaté le 19/12). La chaîne doit passer
    par les remplacements officiels gpt-oss."""
    seen_models = []

    def fake_post(url, headers=None, json=None, timeout=None):
        seen_models.append(json["model"])
        if "groq" in url:
            return _Resp(200, {"choices": [{"message": {"content": "{\"ok\": true}"}}]})
        return _Resp(200, {"choices": [{"message": {"content": ""}}]})

    monkeypatch.setattr(bot, "request_key_from_orchestrator", lambda name, fallback: "key")
    monkeypatch.setattr(bot.requests, "post", fake_post)
    out = bot.call_llm_json("prompt")
    assert "ok" in out
    assert "llama-3.1-8b-instant" not in seen_models
    assert "llama-3.3-70b-versatile" not in seen_models
    assert "openai/gpt-oss-20b" in seen_models


def test_llm_retry_sur_reponse_vide(monkeypatch):
    """Une réponse vide transitoire ne doit pas coûter l'article : le même
    fournisseur est réessayé une fois."""
    calls = {"n": 0}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return _Resp(200, {"choices": [{"message": {"content": ""}}]})
        return _Resp(200, {"choices": [{"message": {"content": "{\"ok\": true}"}}]})

    monkeypatch.setattr(bot, "request_key_from_orchestrator", lambda name, fallback: "key" if name == "openrouter" else "")
    monkeypatch.setattr(bot.requests, "post", fake_post)
    assert "ok" in bot.call_llm_json("prompt")
    assert calls["n"] == 2


def test_surerank_route_officielle_et_relecture(monkeypatch):
    """L'écriture passe par /surerank/v1/post/seo-settings et la
    confirmation relit la même route (l'ancien chemin wp/v2 répondait 200
    sans persister)."""
    calls = []

    def fake_post(url, json=None, auth=None, headers=None, timeout=None):
        calls.append(("POST", url, json))
        return _Resp(200, {"success": True})

    def fake_get(url, params=None, auth=None, headers=None, timeout=None):
        calls.append(("GET", url, params))
        return _Resp(200, {"data": {"page_title": "Titre SEO", "page_description": "Description SEO."}})

    monkeypatch.setattr(bot.requests, "post", fake_post)
    monkeypatch.setattr(bot.requests, "get", fake_get)
    assert bot.write_surerank_meta(42, "Titre SEO", "Description SEO.", "mot cle") is True
    assert calls[0][1].endswith("/wp-json/surerank/v1/post/seo-settings")
    assert calls[0][2]["metaData"]["focus_keyword"] == "mot cle"
    assert calls[1][0] == "GET"


def test_surerank_repli_si_route_absente(monkeypatch):
    def fake_post(url, json=None, auth=None, headers=None, timeout=None):
        if "surerank/v1" in url:
            return _Resp(404, {})
        return _Resp(200, {"meta": {"_surerank_meta": {"page_title": "Titre SEO"}}})

    def fake_get(url, params=None, auth=None, headers=None, timeout=None):
        return _Resp(200, {"meta": {}})

    monkeypatch.setattr(bot.requests, "post", fake_post)
    monkeypatch.setattr(bot.requests, "get", fake_get)
    assert bot.write_surerank_meta(42, "Titre SEO", "Description SEO.") is True


def test_groq_sans_json_mode():
    src = open(os.path.join(os.path.dirname(__file__), "..", "bot.py"), encoding="utf-8").read()
    groq_block = src[src.index("for groq_model in"):src.index("if not providers")]
    assert '"json_mode": False' in groq_block
    assert 'if provider.get("json_mode", True)' in src


def test_erreur_http_journalisee_avec_corps():
    src = open(os.path.join(os.path.dirname(__file__), "..", "bot.py"), encoding="utf-8").read()
    assert "response.text[:300]" in src


# ------------------------------------------------------- backfill métas

def test_meta_defectueuse_collee_au_site():
    assert bot._meta_description_defectueuse("ActuTv09Trois morts dans un accident en Ariège.") is True
    assert bot._meta_description_defectueuse("actu tv 09 : les faits du jour en Ariège.") is True


def test_meta_defectueuse_tronquee_ou_absente():
    assert bot._meta_description_defectueuse("") is True
    assert bot._meta_description_defectueuse("Un accident a eu lieu ce matin sur la route de…") is True
    assert bot._meta_description_defectueuse("Un accident a eu lieu ce matin sur la route de Foix") is True
    assert bot._meta_description_defectueuse("Phrase complète mais beaucoup trop longue. " * 6) is True


def test_meta_saine_conservee():
    assert bot._meta_description_defectueuse(
        "Trois morts dans une collision sur l'A9 près de Narbonne : le parquet a ouvert une enquête."
    ) is False


def test_backfill_metas_reecrit_et_borne(monkeypatch):
    posts = [
        {"id": 3741, "title": {"rendered": "Ex-condamné"}, "excerpt": {"rendered": "<p>Un Néerlandais expulsé est revenu après un changement de nom légal et a été interdit de territoire pour dix ans.</p>"}, "slug": "x"},
        {"id": 3800, "title": {"rendered": "Article sain"}, "excerpt": {"rendered": "<p>Extrait.</p>"}, "slug": "y"},
    ]
    metas = {
        3741: {"page_title": "Ex-condamné", "page_description": "ActuTv09Ex-condamné repasse la"},
        3800: {"page_title": "Article sain", "page_description": "Une description complète et saine qui se termine proprement."},
    }
    written = {}

    class Resp:
        def __init__(self, code, payload):
            self.status_code = code
            self._p = payload

        def json(self):
            return self._p

    def fake_get(url, params=None, **kwargs):
        if "seo-settings" in url:
            return Resp(200, {"data": metas[params["post_id"]]})
        return Resp(200, posts)

    def fake_write(post_id, seo_title, meta_description, focus_keyword=""):
        written[post_id] = meta_description
        return True

    monkeypatch.setattr(bot.requests, "get", fake_get)
    monkeypatch.setattr(bot, "write_surerank_meta", fake_write)
    assert bot.backfill_metas() == 1
    assert 3741 in written and 3800 not in written
    assert len(written[3741]) <= bot.MAX_META_LEN
    assert not bot._meta_description_defectueuse(written[3741])


# ------------------------------------------- rattrapages sans repli score 0

def test_rattrapages_sans_repli_paysager():
    src = open(os.path.join(os.path.dirname(__file__), "..", "bot.py"), encoding="utf-8").read()
    assert src.count("allow_fallback=False") >= 2
    assert "if allow_fallback:" in src


def test_reponse_tronquee_detectee():
    src = open(os.path.join(os.path.dirname(__file__), "..", "bot.py"), encoding="utf-8").read()
    assert 'finish_reason' in src
    assert "JSON illisible" in src
