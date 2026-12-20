"""Triplé neige du 19/12/2026 (articles 3809, 3841, 3849) : le même
épisode de vigilance publié trois fois parce que les titres ne
partageaient qu'un jeton météo et le lieu, et que « neige »/« neigeux »
ne se recouvraient pas.
"""
import bot


T_3809 = "Vigilance jaune vent et orages dans le Béarn samedi"
T_3841 = "Vigilance jaune neige-verglas dans quatre départements"
T_3849 = "Un épisode neigeux important annoncé dans les Pyrénées"


def test_snow_triplicate_second_is_duplicate():
    assert bot.is_already_published(T_3841, [bot.normalize_text(T_3809)]) is True


def test_snow_triplicate_third_is_duplicate():
    existing = [bot.normalize_text(T_3809), bot.normalize_text(T_3841)]
    assert bot.is_already_published(T_3849, existing) is True


def test_canonical_neigeux_maps_to_neige():
    assert "neige" in bot._title_tokens("Épisode neigeux annoncé")
    assert "neigeux" not in bot._title_tokens("Épisode neigeux annoncé")


def test_distinct_weather_other_place_passes():
    existing = [bot.normalize_text("Vigilance jaune neige-verglas dans quatre départements")]
    assert bot.is_already_published("Canicule annoncée en Bretagne la semaine prochaine", existing) is False


def test_distinct_snow_other_region_passes():
    existing = [bot.normalize_text(T_3841)]
    assert bot.is_already_published("Premières neiges sur les Alpes du Nord", existing) is False


def test_unrelated_article_passes():
    existing = [bot.normalize_text(T_3809), bot.normalize_text(T_3841)]
    assert bot.is_already_published("Le marché de Noël de Foix ouvre ses portes", existing) is False
