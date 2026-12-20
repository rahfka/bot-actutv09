"""Une photo hors d'Europe ne doit pas illustrer un article local."""
import os
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

from bot import _photo_foreign, _photo_offtopic, _score_unsplash_photo


def _photo(alt, tags=(), country=""):
    return {
        "alt_description": alt,
        "description": "",
        "tags": [{"title": t} for t in tags],
        "location": {"country": country},
        "width": 1600,
        "height": 1000,
    }


def test_scene_asiatique_etrangere():
    p = _photo("women working in a green field in India", ("farmer", "field"))
    assert _photo_foreign(p) is True
    assert _photo_offtopic(p, ["woman farmer working field"], local=True) is True
    assert _score_unsplash_photo(p, "woman farmer field", local=True) == 0


def test_pays_non_europeen_via_location():
    p = _photo("woman farmer in a field", ("farmer",), country="Bangladesh")
    assert _photo_foreign(p) is True


def test_scene_francaise_acceptee():
    p = _photo("woman farmer driving a tractor in France", ("farmer", "tractor", "france"), country="France")
    assert _photo_foreign(p) is False
    assert _photo_offtopic(p, ["woman farmer tractor"], local=True) is False
    assert _score_unsplash_photo(p, "woman farmer tractor", local=True) >= 3


def test_monde_non_concerne():
    p = _photo("women working in a green field in India", ("farmer",))
    assert _photo_offtopic(p, ["woman farmer field"], local=False) is False
    assert _score_unsplash_photo(p, "woman farmer field", local=False) >= 3


def test_sans_marqueur_pas_rejete_sur_geographie():
    p = _photo("woman farmer in a wheat field", ("farmer", "wheat"))
    assert _photo_foreign(p) is False


def test_police_britannique_rejetee():
    p = _photo("police car at night in London", ("police", "car"))
    assert _photo_foreign(p) is True
    p2 = _photo("police car at night", ("police",), country="United Kingdom")
    assert _photo_foreign(p2) is True


def test_paysage_espagnol_accepte():
    p = _photo("snowy pyrenees mountains", ("mountain",), country="Spain")
    assert _photo_foreign(p) is False
