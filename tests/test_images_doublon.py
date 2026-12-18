"""Anti-doublon visuel ActuTV09 (18/12/2026) : même photo sur 3 articles."""
import os
os.environ.setdefault("WP_URL", "https://example.test")
os.environ.setdefault("WP_USER", "bot")
os.environ.setdefault("WP_APP_PASS", "x")
import bot


def _photo(pid, alt):
    return {"id": pid, "alt_description": alt, "description": "", "tags": []}


def test_pick_exclut_les_photos_utilisees():
    results = [_photo("a", "car crash accident"), _photo("b", "car crash street")]
    chosen = bot._pick_unused_photo(results, "car crash", "", {"a"})
    assert chosen["id"] == "b"


def test_pick_toutes_utilisees():
    results = [_photo("a", "car crash")]
    assert bot._pick_unused_photo(results, "car crash", "", {"a"}) is None


def test_unsplash_id_lu_dans_description():
    media = {"description": {"rendered": "<p>unsplash_id:AbC-123_x</p>"}}
    assert bot._unsplash_id_from_media(media) == "AbC-123_x"
    assert bot._unsplash_id_from_media({}) == ""


def test_signature_media():
    media = {"media_details": {"filesize": 12345, "width": 1080, "height": 720}}
    assert bot._media_signature(media) == (12345, 1080, 720)


def test_quota_unsplash_lu_et_affiche():
    bot._UNSPLASH_QUOTA.update({"limit": None, "remaining": None})
    assert "non lu" in bot.unsplash_quota_line()
    bot._note_unsplash_quota({"X-Ratelimit-Limit": "50", "X-Ratelimit-Remaining": "37"})
    assert bot.unsplash_quota_line() == "[Images] Quota Unsplash : 37/50 requêtes restantes cette heure"
    bot._note_unsplash_quota({"X-Ratelimit-Limit": "50", "X-Ratelimit-Remaining": "4"})
    assert "marge faible" in bot.unsplash_quota_line()
