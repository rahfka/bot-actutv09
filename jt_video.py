"""Prototype JT vidéo ActuTV09 — SHADOW uniquement.

Aucune publication automatique : ce module ne contient aucun appel
WordPress. Il prépare un plan (script + prompts) à partir d'un article,
et, seulement avec --execute ET une clé Agnes en variable
d'environnement, crée les clips vidéo via l'API officielle Agnes.
Le résultat est journalisé en JSON pour relecture humaine avant toute
mise en ligne sur actutv09.fr (décision séparée de l'utilisateur).

Agnes (vérifié 25/12/2026, docs officielles agnes-ai.com) :
- modèle `agnes-video-2.5-flash` : 720P uniquement, clips 4-12 s,
  prix d'essai « Angel User » 0 $/s en promotion limitée
  (prix catalogue 0,025 $/s) — gratuit temporaire, pas garanti ;
- création : POST https://apihub.agnes-ai.com/v1/videos
- suivi : GET /agnesapi?video_id=<id>&model_name=agnes-video-2.5-flash
- CGU : Agnes ne revendique pas la propriété des sorties ; étiquetage
  IA à ne pas retirer, divulgation à la charge du publieur.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

import requests

AGNES_BASE = os.environ.get("AGNES_BASE_URL", "https://apihub.agnes-ai.com").rstrip("/")
AGNES_MODEL = "agnes-video-2.5-flash"
CLIP_SECONDS = 8          # dans la fourchette 4-12 s du modèle flash
MAX_CLIPS = 4             # JT court : 4 x 8 s = 32 s max
AI_DISCLOSURE = "Vidéo générée par intelligence artificielle à partir de l'article ci-dessus."
RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 5          # 503 Agnes observé le 25/12 : réessayer, pas échouer
RETRY_BASE_S = 10         # backoff exponentiel 10, 20, 40, 80 s (plafond 120)


def _request_with_retry(call, sleep=time.sleep):
    """Appel Agnes avec retry sur 429/5xx et erreurs réseau transitoires.

    Respecte Retry-After si fourni. Toute autre erreur (4xx) échoue
    immédiatement, fail-closed. Après MAX_ATTEMPTS, la dernière réponse
    est renvoyée (raise_for_status lèvera) ou l'exception réseau relancée.
    """
    delay = RETRY_BASE_S
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            resp = call()
        except requests.RequestException:
            if attempt == MAX_ATTEMPTS:
                raise
            sleep(delay)
            delay = min(delay * 2, 120)
            continue
        if resp.status_code not in RETRY_STATUSES or attempt == MAX_ATTEMPTS:
            return resp
        retry_after = (resp.headers or {}).get("Retry-After")
        try:
            wait = min(int(retry_after), 300) if retry_after else delay
        except (TypeError, ValueError):
            wait = delay
        print(f"Agnes {resp.status_code}, nouvel essai {attempt + 1}/"
              f"{MAX_ATTEMPTS} dans {wait}s", file=sys.stderr)
        sleep(wait)
        delay = min(delay * 2, 120)

# Article de test intégré : utilisé quand --article est absent, pour que
# le workflow GitHub Actions manuel (`python jt_video.py --execute`)
# fonctionne tel quel pour le premier clip de validation. Ce n'est pas
# un vrai article : le journal le marque article_source="test".
TEST_ARTICLE = {
    "title": "Test JT vidéo ActuTV09",
    "summary": "Ceci est un clip de test du journal vidéo ActuTV09 en Ariège.",
    "source_url": "",
    "category": "Test",
}


def build_plan(article: dict) -> dict:
    """Plan shadow : script parlé + prompts B-roll, aucun appel réseau."""
    title = (article.get("title") or "").strip()
    summary = (article.get("summary") or "").strip()
    if not title or not summary:
        raise ValueError("article incomplet : title et summary requis")
    sentences = [s.strip() for s in summary.replace("\n", " ").split(".") if s.strip()]
    segments = ([title] + sentences)[:MAX_CLIPS]
    clips = []
    for i, text in enumerate(segments):
        clips.append({
            "index": i,
            "narration": text.rstrip(".") + ".",
            "seconds": str(CLIP_SECONDS),
            "prompt": (
                "Generic local news B-roll, Ariège France, neutral documentary "
                "style, no real person, no face close-up, no text, no logo, "
                f"illustrating: {text}"
            ),
        })
    return {
        "mode": "shadow",
        "publish": False,
        "source_url": article.get("source_url", ""),
        "category": article.get("category", ""),
        "title": title,
        "disclosure": AI_DISCLOSURE,
        "model": AGNES_MODEL,
        "size": "720P",
        "aspect_ratio": "16:9",
        "clips": clips,
    }


def create_clip(session, api_key: str, clip: dict, sleep=time.sleep) -> str:
    resp = _request_with_retry(lambda: session.post(
        f"{AGNES_BASE}/v1/videos",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "model": AGNES_MODEL,
            "mode": "text",
            "prompt": clip["prompt"],
            "seconds": clip["seconds"],
            "size": "720P",
            "aspect_ratio": "16:9",
            "n": 1,
        },
        timeout=60,
    ), sleep=sleep)
    resp.raise_for_status()
    data = resp.json()
    video_id = data.get("video_id") or data.get("id") or data.get("task_id")
    if not video_id:
        raise RuntimeError(f"réponse Agnes sans video_id : {sorted(data)}")
    return str(video_id)


def poll_clip(session, api_key: str, video_id: str,
              timeout_s: int = 900, sleep=time.sleep) -> dict:
    deadline = time.monotonic() + timeout_s
    while True:
        resp = _request_with_retry(lambda: session.get(
            f"{AGNES_BASE}/agnesapi",
            headers={"Authorization": f"Bearer {api_key}"},
            params={"video_id": video_id, "model_name": AGNES_MODEL},
            timeout=60,
        ), sleep=sleep)
        resp.raise_for_status()
        data = resp.json()
        status = (data.get("status") or "").lower()
        if status == "completed":
            if not data.get("url"):
                raise RuntimeError("clip completed sans url")
            return {"video_id": video_id, "status": status, "url": data["url"]}
        if status == "failed":
            raise RuntimeError(f"clip Agnes échoué : {video_id}")
        if time.monotonic() > deadline:
            raise TimeoutError(f"clip Agnes en attente > {timeout_s}s : {video_id}")
        sleep(5)


def run(article: dict, execute: bool, session=None) -> dict:
    plan = build_plan(article)
    if not execute:
        plan["executed"] = False
        return plan
    api_key = os.environ.get("AGNES_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("AGNES_API_KEY absente : aucun appel, rien généré")
    session = session or requests.Session()
    results = []
    for clip in plan["clips"]:
        video_id = create_clip(session, api_key, clip)
        results.append(poll_clip(session, api_key, video_id))
    plan["executed"] = True
    plan["results"] = results
    return plan


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="JT vidéo ActuTV09 (shadow)")
    parser.add_argument("--article", default=None,
                        help="JSON {title, summary, source_url, category} ; "
                             "absent = article de test intégré")
    parser.add_argument("--execute", action="store_true",
                        help="appeler réellement Agnes (défaut : plan seul)")
    parser.add_argument("--out", default="jt-video-journal.json")
    args = parser.parse_args(argv)
    if args.article:
        with open(args.article, encoding="utf-8") as fh:
            article = json.load(fh)
        article_source = "file"
    else:
        article = dict(TEST_ARTICLE)
        article_source = "test"
    try:
        journal = run(article, execute=args.execute)
        journal["article_source"] = article_source
    except Exception as exc:  # fail-closed : journaliser, ne rien publier
        journal = {"mode": "shadow", "publish": False,
                   "article_source": article_source, "error": str(exc)}
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(journal, fh, ensure_ascii=False, indent=2)
        print(f"ÉCHEC shadow : {exc}", file=sys.stderr)
        return 2
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(journal, fh, ensure_ascii=False, indent=2)
    print(f"Plan shadow écrit : {args.out} ({len(journal['clips'])} clips, "
          f"exécuté={journal['executed']}, publication=NON)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
