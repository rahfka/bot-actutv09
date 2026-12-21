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


def test_carte_contient_note_et_lien():
    card = bot._fd_best_card(_post(), 87.0)
    assert "Note SEO 87/100" in card
    assert "https://www.actutv09.fr/x/" in card


def test_marqueurs_bloc():
    assert bot.FD_BEST_START == "<!-- FD-BEST-START -->"
    assert bot.FD_BEST_END == "<!-- FD-BEST-END -->"
