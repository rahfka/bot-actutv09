"""Trafic local ActuTV09 (25/12/2026) : utilité, ancrage, diversité, maillage."""

import bot


def test_sujet_utile_ariege_devant_politique_sans_lieu():
    utile = bot.score_entry_importance(
        "Vigilance neige : circulation difficile en Ariège",
        "La préfecture appelle à la prudence sur les routes de l'Ariège.",
    )
    generique = bot.score_entry_importance(
        "Le gouvernement annonce un nouveau plan national",
        "Un plan présenté à l'Assemblée, sans mesure locale annoncée.",
    )
    assert utile > generique + 10


def test_sans_ancrage_local_penalise():
    avec = bot.score_entry_importance("Travaux sur la RN20 à Foix", "Déviation en Ariège.")
    sans = bot.score_entry_importance("Travaux sur une route nationale", "Déviation annoncée.")
    assert avec > sans


def test_clickbait_penalise():
    sobre = bot.score_entry_importance("Festival de musique à Pamiers", "Concerts en Ariège.")
    buzz = bot.score_entry_importance(
        "Festival insolite à Pamiers, vous ne devinerez jamais",
        "Un buzz viral en Ariège.",
    )
    assert sobre > buzz


def test_monde_non_affecte_par_utilite_locale():
    # Le score Monde ne doit pas hériter des bonus/pénalités locaux.
    s = bot.score_entry_importance("Sommet de l'ONU sur le climat", "Accord attendu.", is_world=True)
    assert s >= 8


def test_diversite_locale_penalise_theme_dominant():
    recents = ["neige vigilance ariege", "meteo neige foix"]
    assert bot._local_diversity_penalty("Vigilance neige en Ariège", "", recents) == 6
    assert bot._local_diversity_penalty("Recrutement à l'hôpital de Foix", "", recents) == 0


def test_maillage_choisit_article_proche_pas_dernier():
    posts = [
        {"title": "Météo : neige attendue sur les Pyrénées", "link": "https://x/meteo"},
        {"title": "Rugby : victoire du club de Foix", "link": "https://x/rugby"},
    ]
    chosen = bot._best_internal_link(posts, "rugby Foix victoire club")
    assert chosen["link"] == "https://x/rugby"


def test_flux_locaux_utiles_presents():
    joined = " ".join(bot.LOCAL_RSS_SOURCES)
    assert "vigilance" in joined and "recrutement" in joined and "festival" in joined
