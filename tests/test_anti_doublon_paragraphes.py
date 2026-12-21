"""Garde-fou anti-doublon de paragraphes (article 3964 du 21/12/2026)."""

import bot

PARA = (
    "Les gendarmes de la brigade de Foix ont interpellé un homme de "
    "34 ans mardi soir après une course-poursuite sur la RN20."
)


def test_paragraphe_duplique_retire():
    html = f"<p>{PARA}</p><h2>Suite</h2><p>Autre texte suffisamment long pour passer le seuil.</p><p>{PARA}</p>"
    out = bot.dedupe_paragraphs(html)
    assert out.count("course-poursuite") == 1


def test_premiere_occurrence_conservee():
    html = f"<p>{PARA}</p><p>{PARA}</p>"
    out = bot.dedupe_paragraphs(html)
    assert out.count("brigade de Foix") == 1


def test_paragraphe_court_epargne():
    html = "<p>À suivre.</p><p>À suivre.</p>"
    out = bot.dedupe_paragraphs(html)
    assert out.count("À suivre") == 2


def test_sans_doublon_inchange():
    html = f"<p>{PARA}</p><p>Un second paragraphe distinct et assez long lui aussi.</p>"
    out = bot.dedupe_paragraphs(html)
    assert "brigade de Foix" in out
    assert "second paragraphe" in out


def test_ensure_seo_applique_anti_doublon():
    html = f"<p>{PARA}</p><p>{PARA}</p>"
    out = bot.ensure_seo_structure_and_keyword(
        html, "Foix", "Meta de test.", "https://www.actutv09.fr", []
    )
    assert out.count("course-poursuite") == 1
