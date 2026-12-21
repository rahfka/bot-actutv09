"""Double catégorisation géographie + rubrique (demande du 21/12/2026)."""
import os

os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

import bot


def test_fd_ariege_double_categorie():
    cats = bot.categories_for_article(
        "Faits divers", False, "Accident mortel à Foix", "Un homme a perdu la vie."
    )
    assert cats == ["Ariège", "Faits Divers"]


def test_fd_toulouse_double_categorie():
    cats = bot.categories_for_article(
        "Faits divers", False, "Incendie à Toulouse", "Les pompiers sont intervenus."
    )
    assert cats == ["Midi pyrénées", "Faits Divers"]


def test_societe_ariege():
    cats = bot.categories_for_article(
        "Société", False, "Le CCAS de Saint-Girons distribue des repas", ""
    )
    assert cats == ["Ariège", "Société"]


def test_local_midi_sans_theme():
    cats = bot.categories_for_article(
        "Midi pyrénées", False, "Le marché de Montauban fête ses 100 ans", ""
    )
    assert cats == ["Midi pyrénées"]


def test_monde_inchange():
    assert bot.categories_for_article("Monde", True, "Sommet à Bruxelles", "") == ["Monde"]


def test_est_fait_divers():
    assert bot.est_fait_divers("Un cambriolage à Pamiers", "Les gendarmes enquêtent.")
    assert not bot.est_fait_divers("Présidentielle 2027 à Niaux", "Les enjeux locaux.")


def test_cibles_fd_ariege_depuis_fd_seul():
    cibles = bot._categories_cibles_reclassement("ariege", {"Faits Divers"}, True)
    assert cibles == {"Ariège", "Faits Divers"}


def test_cibles_politique_sort_de_fd():
    cibles = bot._categories_cibles_reclassement("ariege", {"Faits Divers"}, False)
    assert cibles == {"Ariège", "Société"}


def test_cibles_deja_bon():
    assert (
        bot._categories_cibles_reclassement(
            "midi", {"Midi pyrénées", "Faits Divers"}, True
        )
        is None
    )


def test_cibles_monde_jamais_touche():
    assert bot._categories_cibles_reclassement("ariege", {"Monde"}, True) is None


def test_cibles_zone_inconnue_rien():
    assert bot._categories_cibles_reclassement("inconnu", {"Société"}, False) is None
