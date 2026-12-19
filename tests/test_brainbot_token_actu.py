import importlib.util, os, sys, types
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")
os.environ["BRAINBOT_BOT_TOKEN"] = "tok-test"
spec = importlib.util.spec_from_file_location("actu_bot_token", os.path.join(os.path.dirname(__file__), "..", "bot.py"))
bot = importlib.util.module_from_spec(spec)
sys.modules.setdefault("feedparser", types.ModuleType("feedparser"))
spec.loader.exec_module(bot)


def test_token_bot_dans_les_en_tetes():
    headers = bot._orchestrator_headers()
    assert headers.get("X-Bot-Token") == "tok-test"
