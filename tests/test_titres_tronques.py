"""Titres tronqués : jamais de mot de liaison final (constat du 22/12/2026).

En production, la coupe à 58/60 caractères laissait des titres amputés :
« Sauvegarde du desman : Ariège mobilise 3 100 km de »,
« Villefranche-de-Rouergue : femmes à l'honneur en », etc.
"""
import os

os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

import bot


def test_titre_coupe_ne_finit_pas_par_de():
    titre = "Sauvegarde du desman : Ariège mobilise 3 100 km de cours d'eau"
    resultat = bot.format_seo_title(titre)
    assert not resultat.lower().endswith(" de")
    assert len(resultat) <= bot.TARGET_TITLE_MAX


def test_titre_coupe_ne_finit_pas_par_en():
    titre = "Villefranche-de-Rouergue : les femmes à l'honneur en agriculture locale"
    resultat = bot.format_seo_title(titre)
    assert not resultat.lower().endswith(" en")


def test_titre_court_termine_par_liaison_nettoye():
    # Même sous la limite, un titre terminé par un mot de liaison est nettoyé.
    assert bot.format_seo_title("Une application pour suivre l'actualité des") == \
        "Une application pour suivre l'actualité"


def test_plusieurs_mots_de_liaison_finaux():
    assert bot._strip_dangling_title_words("Un titre qui se termine par de la") == \
        "Un titre qui se termine"


def test_titre_complet_inchange():
    titre = "Patinoire installée pour petits et grands en Ariège"
    assert bot.format_seo_title(titre) == titre


def test_enforce_max_chars_sans_option_inchange():
    # Les méta-descriptions gardent le comportement historique.
    texte = "Une phrase de description qui se termine par de la matière grise"
    assert len(bot.enforce_max_chars(texte, 40)) <= 40
