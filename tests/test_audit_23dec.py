import bot


def test_etalement_anti_rafale():
    assert bot.quota_cible_cumulee(7) == 1
    assert bot.quota_cible_cumulee(12) == 2
    assert bot.quota_cible_cumulee(15) == 3
    assert bot.quota_cible_cumulee(21) == 4
    b = bot.budget_publication_run(7, quota_publies=0)
    assert b["fd_max"] == 1 and b["quota_max"] == 1 and b["total_max"] == 2
    b = bot.budget_publication_run(21, quota_publies=1)
    assert b["quota_max"] == 3 and b["total_max"] == 3


def test_faits_divers_strict():
    assert not bot.est_fait_divers("Hommage aux pompiers pour la Sainte-Barbe à Foix", "cérémonie")
    assert not bot.est_fait_divers("Formation des élus à Pamiers", "gendarmes présents")
    assert not bot.est_fait_divers("Récompense à Auvillar", "distinction remise")
    assert bot.est_fait_divers("Accident grave sur la RN20 à Foix", "pompiers sur place")
    assert bot.est_fait_divers("Incendie de maison à Saint-Girons", "pompiers mobilisés")
    cats = bot.categories_for_article("Faits divers", False, "Hommage aux pompiers à Foix", "cérémonie")
    assert "Faits Divers" not in cats


def test_intro_tronquee_et_quasi_doublon():
    assert bot.intro_tronquee("<p>Un hommage qui souligne la.</p><p>Suite complète ici.</p>")
    assert not bot.intro_tronquee("<p>Un accident grave a eu lieu ce matin sur la RN20 près de Foix en Ariège.</p>")
    html = "<p>Les pompiers sont intervenus rapidement sur les lieux de l'accident ce matin.</p><p>Les pompiers sont intervenus rapidement sur les lieux de l'accident ce matin même.</p>"
    out = bot.dedupe_paragraphs(html)
    assert out.count("Les pompiers") == 1
