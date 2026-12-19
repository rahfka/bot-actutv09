import importlib.util, os, sys, types
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")
spec = importlib.util.spec_from_file_location("actu_bot", os.path.join(os.path.dirname(__file__), "..", "bot.py"))
bot = importlib.util.module_from_spec(spec)
sys.modules.setdefault("feedparser", types.ModuleType("feedparser"))
spec.loader.exec_module(bot)


def test_photo_pertinente_mieux_notee():
    train = {"alt_description": "red train on railway bridge", "tags": [{"title": "train"}]}
    accident = {"alt_description": "car crash on highway road", "tags": [{"title": "car accident"}]}
    kw = "car accident highway"
    assert bot._score_unsplash_photo(accident, kw, "Collision sur autoroute") > bot._score_unsplash_photo(train, kw, "Collision sur autoroute")


def test_photo_sans_texte_score_zero():
    assert bot._score_unsplash_photo({}, "pyrenees landscape") == 0


def test_contexte_titre_compte():
    photo = {"alt_description": "mountain village pyrenees france"}
    assert bot._score_unsplash_photo(photo, "pyrenees landscape", "Village de montagne en Ariège") >= 3


# --- Pertinence v2 (19/12/2026) : seuil, portraits, requêtes anglaises ---

def test_seuil_rejette_photo_hors_sujet():
    colline = {"id": "a", "alt_description": "green hills under cloudy sky", "tags": [{"title": "landscape"}]}
    arena = {"id": "b", "alt_description": "bullfighting arena with crowd", "tags": [{"title": "bullfighting"}]}
    picked = bot._pick_unused_photo([colline, arena], "bullfighting arena", "Corrida à Palavas", set())
    assert picked["id"] == "b"
    assert bot._pick_unused_photo([colline], "bullfighting arena", "Corrida à Palavas", set()) is None


def test_portrait_exclu():
    portrait = {"id": "p", "alt_description": "portrait of smiling elderly woman at home", "tags": [{"title": "portrait"}]}
    secours = {"id": "s", "alt_description": "firefighters rescue team with rope", "tags": [{"title": "rescue"}]}
    assert bot._is_portrait_photo(portrait) is True
    assert bot._is_portrait_photo(secours) is False
    picked = bot._pick_unused_photo([portrait, secours], "firefighters rescue", "Femme retrouvée vivante", set())
    assert picked["id"] == "s"


def test_requetes_anglaises_depuis_francais():
    assert "bullfighting arena" in bot._english_queries_for("Corrida à Palavas-les-Flots déboutée")
    assert "town hall france" in bot._english_queries_for("Maire du Barcarès menacé de perdre son siège")
    assert "firefighters rescue" in bot._english_queries_for("Pompiers Ariège secourent une conductrice")
    assert bot._english_queries_for("Météo douce ce week-end") == []


def test_nettoyage_requetes_llm():
    assert bot._clean_photo_queries(["Mountain Rescue!", "mountain rescue", "ab", 42, "pyrenees village"]) == [
        "mountain rescue",
        "pyrenees village",
    ]
    assert bot._clean_photo_queries("wild boar forest") == ["wild boar forest"]
    assert bot._clean_photo_queries(None) == []


def test_detecteur_hors_sujet():
    colline = {"alt_description": "green meadow with tree in fog", "tags": [{"title": "nature"}]}
    assert bot._photo_offtopic(colline, ["town hall france"], "Maire du Barcarès") is True
    pompiers = {"alt_description": "firefighters spraying water hose", "tags": [{"title": "firefighter"}]}
    assert bot._photo_offtopic(pompiers, ["firefighters rescue"], "Pompiers Ariège") is False
    portrait = {"alt_description": "smiling elderly woman portrait", "tags": []}
    assert bot._photo_offtopic(portrait, ["mountain search rescue"], "Femme retrouvée") is True
    # Sans requête déductible, on ne juge pas une photo non-portrait.
    assert bot._photo_offtopic(colline, [], "Météo douce") is False


def test_requetes_dictionnaire_cas_du_19_decembre():
    # « Disparition de… » = décès/hommage, pas une recherche de personne disparue.
    sheller = bot._english_queries_for("Disparition de William Sheller : Pascal Obispo se confie")
    assert sheller and sheller[0] == "candle memorial flowers"
    assert "mountain search rescue" not in sheller
    # Feu de compteur : « feu » et « hospitalisé » doivent produire des requêtes.
    ales = bot._english_queries_for("Alès homme hospitalisé après un feu de compteur électrique")
    assert ales and ales[0] == "house fire firefighters"
    # Une vraie disparition reste une recherche.
    randonneur = bot._english_queries_for("Un randonneur disparu en montagne, recherches en cours")
    assert "mountain search rescue" in randonneur
