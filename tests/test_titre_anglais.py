import bot


def test_titre_anglais_incident_refuse():
    assert bot.titre_est_anglais(
        "Social media overwhelms parents with unsolicited advice"
    )


def test_titre_francais_accepte():
    assert not bot.titre_est_anglais(
        "Les réseaux sociaux submergent les parents de conseils"
    )
    assert not bot.titre_est_anglais("Incendie à Foix : les pompiers sur place")


def test_nom_propre_etranger_avec_francais_accepte():
    assert not bot.titre_est_anglais("Trump menace l'Iran de nouvelles sanctions")


def test_titre_court_non_bloque():
    assert not bot.titre_est_anglais("Social media")
