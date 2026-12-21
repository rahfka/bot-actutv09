"""Garde-fou anti-remplissage : rejet des articles qui commentent
l'absence d'information au lieu de raconter des faits.

Constat du 21/12/2026 au matin (run de 07:00, articles publiés 3916 et
3928) : les générations issues de sources pauvres en faits atteignaient
le seuil de 420 mots en enchaînant les phrases méta (« les éléments
fournis ne précisent pas… », « aucune autre information n'est
disponible… »). L'article 3919, issu d'une source riche, n'en contient
aucune. Le garde-fou rejette à partir de 3 occurrences ; en dessous,
la prudence d'une phrase reste tolérée.
"""

import importlib.util
import json
import os
import sys
import types

import pytest

os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")
spec = importlib.util.spec_from_file_location(
    "actu_bot_remplissage", os.path.join(os.path.dirname(__file__), "..", "bot.py")
)
bot = importlib.util.module_from_spec(spec)
sys.modules.setdefault("feedparser", types.ModuleType("feedparser"))
spec.loader.exec_module(bot)


def _article_html(paragraphes):
    corps = "".join(f"<p>{p}</p>" for p in paragraphes)
    return (
        "<p><strong>Faits divers Ariège : un sexagénaire a été retrouvé "
        "sain et sauf et hospitalisé pour des examens de santé.</strong></p>"
        "<h2>L'essentiel à retenir</h2><ul><li>La personne a été retrouvée.</li></ul>"
        f"<h2>Déroulement des faits</h2>{corps}"
    )


# Phrases méta reprises des articles 3916/3928 publiés le 21/12/2026.
_REMPLI = _article_html(
    [
        "La date exacte et les circonstances de la disparition ne sont pas "
        "communiquées dans les éléments disponibles.",
        "Le nom et toute autre caractéristique ne sont pas mentionnés dans "
        "les éléments fournis.",
        "Aucune autre information sur la personne n'est fournie.",
        "Il n'est pas possible de savoir plus précisément quand la personne "
        "a été signalée comme disparue.",
        "Les suites de l'hospitalisation ne sont pas détaillées à ce stade.",
    ]
)

# Article propre, sur le modèle de l'article 3919 du même matin.
_PROPRE = _article_html(
    [
        "Bernard Garcia a confirmé son intention de céder la Maison des "
        "Consuls, établissement qu'il gère depuis 32 ans.",
        "Le propriétaire demande à ses successeurs d'aimer, protéger et "
        "faire vivre le bâtiment, autrefois le seul quatre étoiles du "
        "département.",
        "Les collectivités locales suivent le dossier, car la dégradation "
        "d'un établissement historique peut affecter l'attractivité d'une "
        "commune.",
    ]
)


def test_compteur_detecte_le_remplissage_des_cas_reels():
    assert bot.compter_phrases_remplissage(_REMPLI) >= bot.SEUIL_REMPLISSAGE


def test_compteur_laisse_passer_un_article_propre():
    assert bot.compter_phrases_remplissage(_PROPRE) < bot.SEUIL_REMPLISSAGE


def test_compteur_tolere_une_phrase_de_prudence():
    html = _article_html(
        [
            "Le propriétaire n'a pas communiqué de prix de vente, mais il "
            "indique clairement qu'il cherche un repreneur.",
            "La date exacte de la transaction n'est pas précisée.",
        ]
    )
    assert bot.compter_phrases_remplissage(html) < bot.SEUIL_REMPLISSAGE


def _article_json(contenu_html):
    return json.dumps(
        {
            "titre_seo": "Faits divers en Ariège : intervention des secours",
            "slug_url": "faits-divers-ariege-secours",
            "meta_description": (
                "Intervention des secours en Ariège : déroulement des faits, "
                "réactions locales et suites connues pour les habitants du secteur."
            ),
            "mots_cles_seo": ["Faits divers Ariège", "Faits divers", "Ariège"],
            "contenu_html": contenu_html,
            "mots_cles_photo": ["french village street"],
            "nom_categorie": "Faits divers",
        }
    )


def _long(html, n_words=500):
    mots = " ".join(["contexte"] * n_words)
    return html + f"<h2>Contexte</h2><p>{mots}</p>"


def test_rejet_remplissage_malgre_longueur(monkeypatch):
    monkeypatch.setattr(
        bot, "call_llm_json", lambda prompt: _article_json(_long(_REMPLI))
    )
    with pytest.raises(ValueError, match="remplissage"):
        bot.rewrite_article_seo(
            "Disparition inquiétante à Villeneuve",
            "Un sexagénaire retrouvé sain et sauf.",
            "https://example.invalid",
            [],
            forced_category="Faits divers",
        )


def test_publication_article_propre_long(monkeypatch):
    monkeypatch.setattr(
        bot, "call_llm_json", lambda prompt: _article_json(_long(_PROPRE))
    )
    article = bot.rewrite_article_seo(
        "Maison des Consuls à vendre en Ariège",
        "Bernard Garcia met en vente la Maison des Consuls après 32 ans.",
        "https://example.invalid",
        [],
        forced_category="Faits divers",
    )
    assert article["titre_seo"]
