import importlib.util, os, sys, types
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

# Charge bot.py sans exécuter le main (garde __main__), avec des stubs réseau.
spec = importlib.util.spec_from_file_location("actu_bot", os.path.join(os.path.dirname(__file__), "..", "bot.py"))
bot = importlib.util.module_from_spec(spec)
sys.modules.setdefault("feedparser", types.ModuleType("feedparser"))
spec.loader.exec_module(bot)


def test_doublon_cbd_foix_bloque():
    existing = [bot.normalize_text("Foix : relaxe requise pour le producteur de CBD Alain")]
    assert bot.is_already_published("Producteur CBD Ariège jugé au tribunal pour stupéfiants", existing)


def test_deux_accidents_distincts_non_bloques():
    existing = [bot.normalize_text("Collision frontale sur l'A9 près de Montpellier : trois morts")]
    assert not bot.is_already_published("Accident sur l'A9 à Vinassan : un blessé léger", existing)


def test_meme_mot_generique_seul_non_bloque():
    existing = [bot.normalize_text("Un homme jugé au tribunal de Foix pour vol de voiture")]
    assert not bot.is_already_published("Incendie de maison à Pamiers : les pompiers mobilisés", existing)


def test_categorie_locale_jamais_faits_divers():
    # La géographie prime : un sujet ariégeois va en Ariège (jamais Faits divers).
    assert bot.detect_local_category("Accident mortel sur la RN20 à Tarascon", "collision") == "Ariège"
    assert bot.detect_local_category("Le collège de Foix lance un projet lecture", "éducation") == "Ariège"
    assert bot.detect_local_category("Festival de musique à Saint-Girons", "culture") == "Ariège"
    assert bot.detect_local_category("Le collège de Toulouse lance un projet lecture", "éducation") == "Société"
    assert bot.detect_local_category("Accident mortel sur la RN21 à Tarbes", "collision") == "Midi pyrénées"
