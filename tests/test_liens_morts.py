"""Réparation des liens internes morts (articles supprimés)."""
import os
os.environ.setdefault("WP_URL", "https://www.actutv09.fr")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

import bot

BASE = bot.WP_URL


def _post(pid, link, cats, content):
    return {"id": pid, "link": link, "categories": cats, "content": {"raw": content}}


class _Res:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload or []

    def json(self):
        return self._payload


def test_remplace_lien_mort_par_article_meme_categorie(monkeypatch):
    mort = f"{BASE}/abba-gold-biarritz/"
    vivant_fd = f"{BASE}/gazette-ariege/"
    posts = [
        _post(1, vivant_fd, [4], "<p>Article vivant.</p>"),
        _post(2, f"{BASE}/autre/", [4], f'<p>x</p><blockquote><em>À lire aussi : <a href="{mort}">ABBA</a></em></blockquote>'),
    ]
    ecritures = {}

    def fake_get(url, **kw):
        if url.endswith("/wp-json/wp/v2/posts"):
            return _Res(200, posts)
        pid = int(url.rsplit("/", 1)[-1])
        return _Res(200, {"content": {"raw": ecritures.get(pid, "")}})

    def fake_post(url, json=None, **kw):
        pid = int(url.rsplit("/", 1)[-1])
        ecritures[pid] = json["content"]
        return _Res(200, {})

    monkeypatch.setattr(bot.requests, "get", fake_get)
    monkeypatch.setattr(bot.requests, "post", fake_post)
    monkeypatch.setattr(bot, "_lien_interne_mort", lambda u: u == mort)
    assert bot.repair_dead_internal_links() == 1
    assert f'href="{vivant_fd}"' in ecritures[2]
    assert mort not in ecritures[2]


def test_lien_vivant_intact(monkeypatch):
    posts = [_post(1, f"{BASE}/a/", [4], f'<p><a href="{BASE}/b/">b</a></p>')]
    monkeypatch.setattr(bot.requests, "get", lambda url, **kw: _Res(200, posts))
    monkeypatch.setattr(bot, "_lien_interne_mort", lambda u: False)
    assert bot.repair_dead_internal_links() == 0


def test_mort_seulement_sur_404_certain(monkeypatch):
    class R:
        def __init__(self, s):
            self.status_code = s
    monkeypatch.setattr(bot.requests, "head", lambda url, **kw: R(404))
    assert bot._lien_interne_mort("https://x") is True
    monkeypatch.setattr(bot.requests, "head", lambda url, **kw: R(200))
    assert bot._lien_interne_mort("https://x") is False
    def boom(url, **kw):
        raise RuntimeError("timeout")
    monkeypatch.setattr(bot.requests, "head", boom)
    assert bot._lien_interne_mort("https://x") is False
