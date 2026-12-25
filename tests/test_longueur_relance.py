"""Relance d'expansion quand la génération est trop courte.

Constat du 20/12/2026 : les générations de secours (Groq gpt-oss-20b,
OpenRouter en quota journalier épuisé) sont sorties à 239, 268, 280,
306–342 mots et rejetées par le seuil de 420 mots sans seconde chance
(7 rejets dans la journée ; runs de 15h, 17h, 18h04 et 19h). La seule
génération ≥420 mots (511 mots, gpt-oss-120b) a publié. Le correctif :
une relance d'expansion unique avec répartition par section, et le
fournisseur nommé dans les logs en cas de succès.
"""

import importlib.util
import json
import os
import sys
import types

os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")
spec = importlib.util.spec_from_file_location(
    "actu_bot_longueur", os.path.join(os.path.dirname(__file__), "..", "bot.py")
)
bot = importlib.util.module_from_spec(spec)
sys.modules.setdefault("feedparser", types.ModuleType("feedparser"))
spec.loader.exec_module(bot)


def _html(n_words: int) -> str:
    # Paragraphes distincts : deux blocs identiques seraient supprimés
    # par dedupe_paragraphs et le compte de mots chuterait sous le seuil.
    words = " ".join(f"mot{i}" for i in range(n_words))
    words2 = " ".join(f"terme{i}" for i in range(n_words))
    return (
        f"<p><strong>Faits divers Ariège : {words}</strong></p>"
        "<h2>L'essentiel à retenir</h2><ul><li>Point un.</li></ul>"
        f"<h2>Déroulement des faits</h2><p>{words2}</p>"
    )


def _article_json(n_words: int) -> str:
    return json.dumps(
        {
            "titre_seo": "Faits divers en Ariège : intervention des secours",
            "slug_url": "faits-divers-ariege-secours",
            "meta_description": (
                "Intervention des secours en Ariège : déroulement des faits, "
                "réactions locales et suites connues pour les habitants du secteur."
            ),
            "mots_cles_seo": ["Faits divers Ariège", "Faits divers", "Ariège"],
            "contenu_html": _html(n_words),
            "mots_cles_photo": ["french village street"],
            "nom_categorie": "Faits divers",
        }
    )


def _run(monkeypatch, responses):
    calls = []

    def fake_llm(prompt):
        calls.append(prompt)
        return responses[len(calls) - 1]

    monkeypatch.setattr(bot, "call_llm_json", fake_llm)
    result = bot.rewrite_article_seo(
        "Intervention des secours en Ariège",
        "Résumé source de l'intervention.",
        "https://example.test",
        [],
        forced_category="Faits divers",
    )
    return result, calls


def test_article_long_des_la_premiere_generation(monkeypatch):
    result, calls = _run(monkeypatch, [_article_json(260)])
    assert len(calls) == 1
    assert bot.count_html_words(result["contenu_html"]) >= bot.MIN_ARTICLE_WORDS


def test_relance_expansion_apres_article_trop_court(monkeypatch):
    result, calls = _run(monkeypatch, [_article_json(120), _article_json(260)])
    assert len(calls) == 2
    # La relance nomme la longueur rejetée et impose la répartition.
    assert "IMPORTANT LONGUEUR" in calls[1]
    assert "mots" in calls[1]
    assert bot.count_html_words(result["contenu_html"]) >= bot.MIN_ARTICLE_WORDS


def test_rejet_apres_relance_toujours_trop_courte(monkeypatch):
    calls = []

    def fake_llm(prompt):
        calls.append(prompt)
        return _article_json(120)

    monkeypatch.setattr(bot, "call_llm_json", fake_llm)
    try:
        bot.rewrite_article_seo(
            "Intervention des secours en Ariège",
            "Résumé source de l'intervention.",
            "https://example.test",
            [],
            forced_category="Faits divers",
        )
        raise AssertionError("ValueError attendue")
    except ValueError as exc:
        assert "après relance d'expansion" in str(exc)
    assert len(calls) == 2


def test_succes_llm_nomme_le_fournisseur(monkeypatch, capsys):
    class _Resp:
        status_code = 200

        def json(self):
            return {"choices": [{"message": {"content": '{"ok": true}'}}]}

    monkeypatch.setattr(
        bot, "request_key_from_orchestrator", lambda name, fallback: "key"
    )
    monkeypatch.setattr(
        bot.requests, "post", lambda url, headers=None, json=None, timeout=None: _Resp()
    )
    assert "ok" in bot.call_llm_json("prompt")
    out = capsys.readouterr().out
    assert "[LLM] Réponse OpenRouter reçue" in out
