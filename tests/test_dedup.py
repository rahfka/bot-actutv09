"""Anti-doublon : cas réels du 17/12/2026 (doublons A9 publiés à 15h).

Le passage de 15h00 a republié deux événements déjà publiés à 13h52/13h56 :
le titre source RSS ne ressemblait pas assez au titre SEO réécrit par l'IA,
et le titre final n'était jamais revérifié avant publication.
"""

import bot
from bot import is_already_published, normalize_text

# Titres WordPress réellement publiés le 17/12/2026 (normalisés comme le bot).
PUBLIES_17_DEC = [
    normalize_text("Autoroute A9 : trois morts dans un choc avec un contresens"),
    normalize_text("Accident sur l'A9 près de Montpellier, embouteillages"),
    normalize_text("France : plaintes contre Laurent Nuñez classées sans suite"),
]


def test_doublon_exact_montpellier():
    assert is_already_published(
        "Accident sur l'A9 près de Montpellier, embouteillages", PUBLIES_17_DEC
    )


def test_meme_evenement_titre_reecrit():
    # Publié à 15h02 alors que le même choc mortel était déjà en ligne à 13h52.
    assert is_already_published(
        "Trois personnes tuées dans un choc frontal sur l'A9", PUBLIES_17_DEC
    )


def test_titre_source_vs_titre_seo():
    # Forme « titre source RSS » du même événement.
    assert is_already_published(
        "A9 : trois morts dans un choc frontal avec un contresens", PUBLIES_17_DEC
    )


def test_evenement_different_meme_autoroute():
    # Accident distinct (Vinassan), publié à 15h08 : ne doit pas être bloqué.
    assert not is_already_published(
        "Accident près de Vinassan : l'A9 coupée vers l'Espagne", PUBLIES_17_DEC
    )


def test_sujet_sans_rapport():
    assert not is_already_published(
        "Viabilité hivernale : les cols ariégeois rouverts", PUBLIES_17_DEC
    )


def test_publish_candidate_bloque_le_doublon_apres_reecriture(monkeypatch):
    """Le titre final réécrit est revérifié : aucun appel WordPress si doublon."""
    monkeypatch.setattr(bot, "fetch_article_context", lambda link, summary: summary)
    monkeypatch.setattr(
        bot,
        "rewrite_article_seo",
        lambda *a, **k: {
            "titre_seo": "Accident sur l'A9 près de Montpellier, embouteillages",
            "slug_url": "accident-a9-montpellier-embouteillages",
            "nom_categorie": "Faits Divers",
            "mots_cles_seo": [],
            "focus_keyword": "accident a9",
            "mot_cle_photo": "autoroute",
            "meta_description": "x",
            "contenu_html": "<p>x</p>",
        },
    )

    def _interdit(*a, **k):  # aucun effet de bord ne doit avoir lieu
        raise AssertionError("appel interdit pour un doublon")

    monkeypatch.setattr(bot, "get_or_create_category", _interdit)
    monkeypatch.setattr(bot.requests, "post", _interdit)

    item = {"title": "Circulation perturbée sur l'A9", "summary": "s", "link": "https://x.test/a", "score": 5}
    title, cat, indexed, status = bot.publish_candidate(item, list(PUBLIES_17_DEC), [])
    assert title is None and cat is None and status == "doublon"
