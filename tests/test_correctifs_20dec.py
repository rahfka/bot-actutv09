"""Correctifs du 20/12/2026 : détecteur hors-sujet aveuglé par les
jetons génériques (article 3797) et méta sans point final (CI rouge).
"""
import bot


VALLEY_PHOTO = {
    "alt_description": "green valley between mountains under blue sky",
    "description": "Pyrenees landscape in France",
    "tags": [{"title": "france"}, {"title": "pyrenees"}, {"title": "landscape"}, {"title": "nature"}],
}

COURTHOUSE_PHOTO = {
    "alt_description": "columns of a courthouse building",
    "description": "palace of justice facade",
    "tags": [{"title": "courthouse"}, {"title": "law"}, {"title": "architecture"}],
}


def test_valley_photo_is_offtopic_for_trial_article():
    """Cas réel 3797 : « Grands procès France 2027 » illustré par une
    vallée — le jeton générique « france » validait la photo."""
    queries = bot._english_queries_for("Grands procès France 2027 : enjeux et actualités")
    assert queries, "la requête justice doit être déduite du titre"
    assert bot._photo_offtopic(VALLEY_PHOTO, queries, "grands procès 2027") is True


def test_courthouse_photo_is_on_topic():
    queries = bot._english_queries_for("Grands procès France 2027 : enjeux et actualités")
    assert bot._photo_offtopic(COURTHOUSE_PHOTO, queries, "grands procès 2027") is False


def test_generic_tokens_alone_do_not_validate():
    queries = ["courthouse france"]
    assert bot._photo_offtopic(VALLEY_PHOTO, queries) is True


def test_format_meta_description_ends_with_period():
    desc = bot.format_meta_description(
        "Un Néerlandais expulsé est revenu après un changement de nom légal "
        "et a été interdit de territoire pour dix ans",
        "Ex-condamné",
    )
    assert desc.endswith(".")
    assert not bot._meta_description_defectueuse(desc)


def test_format_meta_description_long_text_not_defective():
    long_text = " ".join(["mot"] * 80)
    desc = bot.format_meta_description(long_text, "Titre")
    assert len(desc) <= bot.MAX_META_LEN
    assert not bot._meta_description_defectueuse(desc)
