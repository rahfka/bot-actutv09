"""Bloc Faits divers de l'accueil trié par note (demande du 21/12/2026)."""
import os

os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

import bot


def _post(title="Un titre de fait divers assez long pour la note", words=500, media=1, faq=True):
    body = " ".join(["mot"] * words)
    faq_html = "<p>Questions fréquentes</p>" if faq else ""
    return {
        "id": 1,
        "title": {"rendered": title},
        "excerpt": {"rendered": "x" * 140},
        "content": {"rendered": f"<p>{body}</p><a href='https://www.actutv09.fr/x'>lien</a>{faq_html}"},
        "featured_media": media,
        "link": "https://www.actutv09.fr/x/",
    }


def test_note_qualite_article_complet():
    assert bot._note_qualite_article(_post()) == 100


def test_note_qualite_article_faible():
    note = bot._note_qualite_article(_post(title="Court", words=50, media=0, faq=False))
    assert note < 50


def test_carte_sans_note_publique():
    # La note sert au tri, elle ne doit jamais s'afficher publiquement
    # (constat du contrôle qualité du 22/12/2026).
    card = bot._fd_best_card(_post(), 87.0)
    assert "Note SEO" not in card
    assert "https://www.actutv09.fr/x/" in card


def test_marqueurs_bloc():
    assert bot.FD_BEST_START == "<!-- FD-BEST-START -->"
    assert bot.FD_BEST_END == "<!-- FD-BEST-END -->"


class _FakeResponse:
    status_code = 200

    def json(self):
        return [{"name": "Faits divers", "id": 4}]


def test_categorie_faits_divers_casse_majuscule(monkeypatch):
    """Régression 21/12 : « Faits Divers » retombait sur Midi pyrénées
    (garde sensible à la casse), le bloc accueil affichait les Midi."""
    seen = {}

    def fake_get(url, params=None, **kwargs):
        seen.update(params or {})
        return _FakeResponse()

    monkeypatch.setattr(bot.requests, "get", fake_get)
    assert bot.get_or_create_category("Faits Divers") == 4
    assert seen.get("search") == "Faits divers"


def test_appels_categorie_litteraux_autorises():
    """Chaque nom de catégorie littéral passé à get_or_create_category
    doit figurer tel quel dans ALLOWED_CATEGORIES."""
    import pathlib
    import re

    source = pathlib.Path(bot.__file__).read_text(encoding="utf-8")
    litteraux = re.findall(r'get_or_create_category\("([^"]+)"\)', source)
    assert litteraux
    for nom in litteraux:
        assert nom in bot.ALLOWED_CATEGORIES, nom
