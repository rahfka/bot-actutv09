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
