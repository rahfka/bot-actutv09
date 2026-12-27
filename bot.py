from datetime import datetime, timezone
import html as _html
import json
import os
import re
import time
import unicodedata
from urllib.parse import parse_qs, unquote, urlparse
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
import feedparser
import requests

PARIS_TZ = ZoneInfo("Europe/Paris")

WP_URL = os.environ["WP_URL"].strip().rstrip("/")
WP_USER = os.environ["WP_USER"].strip()
WP_APP_PASS = os.environ["WP_APP_PASS"].strip()
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip().strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip().strip()
UNSPLASH_ACCESS_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
INDEXNOW_KEY = os.environ.get("INDEXNOW_KEY", "").strip()
INDEXNOW_KEY_LOCATION = os.environ.get("INDEXNOW_KEY_LOCATION", "").strip()
FORCED_SLOT = os.environ.get("FORCED_SLOT", "auto").strip().lower()

# Variables pour relier bot-actutv09 à l'orchestrateur brainbot
BRAINBOT_URL = os.environ.get("BRAINBOT_URL", "").strip().rstrip("/")
BRAINBOT_REPORT_PATH = os.environ.get("BRAINBOT_REPORT_PATH", "/api/report").strip()
BRAINBOT_BOT_KEY = os.environ.get("BRAINBOT_BOT_KEY", "actu").strip()
BRAINBOT_BOT_TOKEN = os.environ.get("BRAINBOT_BOT_TOKEN", "").strip()
ORCHESTRATOR_SECRET = os.environ.get("ORCHESTRATOR_SECRET", "").strip().strip()
BOT_NAME = os.environ.get("BOT_NAME", "bot-actutv09").strip()

WP_AUTH = (WP_USER, WP_APP_PASS)
HEADERS_WP = {"User-Agent": "ActuTV09Bot/2.3"}
HEADERS_RSS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}

MAX_TITLE_LEN = 60
TARGET_TITLE_MAX = 58
MAX_META_LEN = 155
MIN_ARTICLE_WORDS = 420

# Plafond dur quotidien (jour de Paris, décision utilisateur 24/12/2026) :
# 4 articles publiés au total, dont 1 Monde maximum. Les 3 autres places
# couvrent ensemble local, Faits divers, Société et toute autre catégorie :
# aucune catégorie n'est exemptée du plafond.
DAILY_TOTAL_MAX = 4
MONDE_DAILY_TARGET = 1
NON_MONDE_DAILY_MAX = 3
LOCAL_DAILY_TARGET = NON_MONDE_DAILY_MAX
FD_MAX_PER_RUN = 3

ALLOWED_CATEGORIES = [
    "Ariège",
    "Midi pyrénées",
    "Faits divers",
    "Société",
    "Monde",
    "Medias",
]

LOCAL_RSS_SOURCES = [
    "https://news.google.com/rss/search?q=Ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Foix+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Pamiers+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Saint-Girons+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Lavelanet+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Tarascon-sur-Ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Mazeres+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Ax-les-Thermes+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Midi+Pyrenees+Ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Occitanie+Ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    # Sujets utiles aux habitants (trafic local recherché, pas seulement
    # l'actualité institutionnelle) : météo/circulation, santé/emploi/
    # éducation, sport/culture. Mêmes filtres de zone ensuite.
    "https://news.google.com/rss/search?q=(meteo+OR+vigilance+OR+neige+OR+circulation+OR+fermeture+OR+travaux)+Ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=(sante+OR+hopital+OR+emploi+OR+recrutement+OR+ecole+OR+college+OR+lycee)+Ariege+when:48h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=(sport+OR+festival+OR+culture+OR+marche+OR+tourisme)+Ariege+when:48h&hl=fr&gl=FR&ceid=FR:fr",
]

FAITS_DIVERS_RSS_SOURCES = [
    "https://news.google.com/rss/search?q=(accident+OR+gendarmerie+OR+pompiers+OR+incendie+OR+justice+OR+tribunal)+Ariege+when:48h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=(accident+OR+secours+OR+intervention+OR+interpellation)+Ariege+when:48h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=(faits+divers+OR+gendarmerie+OR+justice)+Midi+Pyrenees+when:48h&hl=fr&gl=FR&ceid=FR:fr",
]

WORLD_RSS_SOURCES = [
    "https://news.google.com/rss/headlines/section/topic/WORLD?hl=fr&gl=FR&ceid=FR:fr",
    "https://www.france24.com/fr/rss",
    "https://www.francetvinfo.fr/monde.rss",
    "https://www.rfi.fr/fr/rss",
    "https://www.lemonde.fr/international/rss_full.xml",
    "https://www.courrierinternational.com/feed/all/rss.xml",
]

FAITS_DIVERS_KEYWORDS = {
    "accident": 4,
    "collision": 4,
    "sortie de route": 4,
    "gendarmerie": 4,
    "gendarmes": 4,
    "pompiers": 4,
    "secours": 3,
    "incendie": 4,
    "feu": 3,
    "justice": 4,
    "tribunal": 4,
    "parquet": 4,
    "procureur": 4,
    "garde a vue": 4,
    "interpellation": 4,
    "enquete": 3,
    "vol": 3,
    "cambriolage": 3,
    "agression": 4,
    "blessé": 3,
    "blesse": 3,
    "victime": 3,
    "secouru": 3,
    "avalanche": 4,
    "recherche": 3,
}

LOCAL_HIGH_IMPORTANCE_KEYWORDS = {
    **FAITS_DIVERS_KEYWORDS,
    "budget": 3,
    "conseil departemental": 4,
    "conseil municipal": 3,
    "prefecture": 4,
    "prefet": 4,
    "hopital": 4,
    "sante": 3,
    "emploi": 3,
    "entreprise": 3,
    "usine": 4,
    "economie": 3,
    "investissement": 4,
    "projet": 2,
    "travaux": 3,
    "route": 3,
    "rn20": 4,
    "tunnel": 4,
    "sncf": 3,
    "train": 3,
    "agriculture": 3,
    "elevage": 3,
    "secheresse": 4,
    "inondation": 4,
    "alerte": 3,
    "election": 4,
    "maire": 3,
    "depute": 3,
    "senateur": 3,
    "education": 3,
    "college": 2,
    "lycee": 2,
    "energie": 3,
    "hydroelectricite": 3,
    "station": 2,
    "ski": 2,
    "midi pyrenees": 4,
    "occitanie": 3,
}

WORLD_HIGH_IMPORTANCE_KEYWORDS = {
    "onu": 4,
    "otan": 4,
    "union europeenne": 4,
    "bruxelles": 3,
    "sommet": 4,
    "diplomatie": 3,
    "accord": 3,
    "traite": 4,
    "cessez-le-feu": 5,
    "conflit": 4,
    "guerre": 4,
    "sanctions": 4,
    "president": 3,
    "premier ministre": 3,
    "gouvernement": 3,
    "election": 4,
    "crise": 4,
    "economie mondiale": 4,
    "inflation": 3,
    "banque centrale": 3,
    "petrole": 3,
    "energie": 3,
    "climat": 3,
    "seisme": 4,
    "ouragan": 4,
    "inondation": 3,
    "alerte": 3,
    "spatial": 3,
    "intelligence artificielle": 3,
}

LOW_IMPORTANCE_KEYWORDS = {
    "horoscope": -6,
    "loto": -6,
    "euromillions": -6,
    "programme tv": -6,
    "necrologie": -4,
    "obseques": -4,
    "chien perdu": -5,
    "chat perdu": -5,
    "vide-grenier": -3,
    "brocante": -3,
    "quiz": -5,
    "people": -5,
    "tapis rouge": -5,
}


# Utilité locale concrète (25/12/2026, priorité revenu ActuTV09) :
# à volume constant (plafond 4/jour), les 3 places non-Monde doivent
# aller aux sujets qu'un habitant cherche/partage — alerte, circulation,
# santé, emploi, école, services, sport/culture du territoire — plutôt
# qu'à la politique nationale sans ancrage local ni au clickbait.
LOCAL_UTILITY_KEYWORDS = {
    "vigilance": 5, "alerte meteo": 5, "neige": 4, "verglas": 4,
    "circulation": 4, "fermeture": 4, "deviation": 4, "coupure": 4,
    "travaux": 3, "recrutement": 4, "embauche": 4, "emploi": 3,
    "hopital": 4, "urgences": 4, "medecin": 3, "pharmacie": 3,
    "ecole": 3, "college": 3, "lycee": 3, "cantine": 3, "transport scolaire": 4,
    "aide": 2, "subvention": 3, "logement": 3, "eau potable": 4,
    "dechets": 3, "marche": 2, "festival": 3, "concert": 2,
    "sport": 2, "rugby": 3, "football": 2, "tourisme": 2,
    "ouverture": 3, "inauguration": 2, "nouveau service": 4,
}
CLICKBAIT_MARKERS = (
    "vous ne devinerez", "incroyable mais vrai", "ca va vous surprendre",
    "le secret", "choquant", "insolite", "buzz", "viral",
)

# Fenêtres de rattrapage (heure de Paris, [début, fin[) : GitHub Actions décale
# ses tâches planifiées, parfois de plusieurs heures. Le bot publie donc ce qui
# manque pour la journée dès qu'un run tombe dans la fenêtre, et les quotas
# journaliers (voir daily_quota_remaining) empêchent tout doublon.
SLOT_WINDOWS = {"11h": (7, 14), "16h": (14, 22)}


def slot_for_paris_hour(hour: int) -> str | None:
    """Créneau correspondant à une heure de Paris, ou None la nuit."""
    for slot, (start, end) in SLOT_WINDOWS.items():
        if start <= hour < end:
            return slot
    return None


def detect_active_slot(force_local: bool = False, now: datetime | None = None) -> str | None:
    """Détermine le créneau actif ('11h' ou '16h') selon l'heure de Paris ou le forçage."""
    if FORCED_SLOT in {"11h", "16h"}:
        return FORCED_SLOT

    now_paris = now or datetime.now(PARIS_TZ)
    slot = slot_for_paris_hour(now_paris.hour)
    if slot:
        return slot

    if FORCED_SLOT == "auto" and force_local:
        return "11h" if now_paris.hour < 14 else "16h"

    return None


def paris_day_bounds_utc(now: datetime | None = None) -> tuple[str, str]:
    """Début du jour de Paris et début d'après-midi (14h Paris), en ISO UTC.

    Sert aux quotas journaliers : l'API WordPress filtre sur des dates UTC,
    mais la « journée » éditoriale est celle de Paris.
    """
    now_paris = now or datetime.now(PARIS_TZ)
    day_start = now_paris.replace(hour=0, minute=0, second=0, microsecond=0)
    afternoon_start = now_paris.replace(hour=14, minute=0, second=0, microsecond=0)
    return (
        day_start.astimezone(timezone.utc).isoformat(),
        afternoon_start.astimezone(timezone.utc).isoformat(),
    )


def daily_quota_remaining(monde_today: int, non_monde_today: int) -> dict:
    """Places restantes sous le plafond dur 4/jour dont Monde max 1.

    non_monde_today compte toutes les publications du jour sans la
    catégorie Monde (local, Faits divers, Société, manuelles...).
    """
    total_today = monde_today + non_monde_today
    total_restant = max(0, DAILY_TOTAL_MAX - total_today)
    local_restant = min(
        max(0, NON_MONDE_DAILY_MAX - non_monde_today), total_restant
    )
    return {
        "monde": monde_today < MONDE_DAILY_TARGET and total_restant > 0,
        "local_restant": local_restant,
        "faits_divers": local_restant > 0,
        "total_restant": total_restant,
    }


def quota_cible_cumulee(hour: int) -> int:
    """Articles quota (Monde+local, cible 4) attendus au plus à cette heure.

    Audit 23/12 : 7 articles en 42 min le matin puis trou de 3h47.
    Étalement 7h-22h : 1 avant 10h, 2 avant 13h, 3 avant 16h, 4 ensuite.
    """
    if hour < 10:
        return 1
    if hour < 13:
        return 2
    if hour < 16:
        return 3
    return DAILY_TOTAL_MAX


def budget_publication_run(hour: int, total_publies: int, fd_publies: int = 0) -> dict:
    """Plafond par run : étalement 7h-22h, jamais de rafale.

    La cible cumulée borne le total du jour à l'heure du run (1 avant 10h,
    2 avant 13h, 3 avant 16h, 4 ensuite), Faits divers inclus.
    """
    quota_max = max(0, quota_cible_cumulee(hour) - total_publies)
    fd_max = min(1 if hour < 20 else 2, quota_max)
    total_max = min(2 if hour < 20 else 3, quota_max)
    return {"fd_max": fd_max, "quota_max": quota_max, "total_max": total_max}


def quotas_snapshot(monde_today: int, local_today: int, faits_divers_today: int = 0) -> dict:
    """État des quotas du jour pour l'affichage brainbot."""
    return {
        "monde": {"done": int(monde_today), "target": MONDE_DAILY_TARGET},
        "local": {"done": int(local_today), "target": LOCAL_DAILY_TARGET},
        "faits_divers": int(faits_divers_today),
        "total": {
            "done": int(monde_today) + int(local_today),
            "target": DAILY_TOTAL_MAX,
        },
    }


def build_surerank_meta(seo_title: str, meta_description: str) -> dict:
    """Champs SEO SureRank d'un article (meta unique _surerank_meta).

    SureRank range le titre et la description SEO de chaque article dans un
    tableau _surerank_meta (clés page_title / page_description). Sans ces
    champs, SureRank retombe sur son modèle global, qui colle le nom du
    site à la description. On écrit donc les valeurs déjà formatées par le
    bot (titre ≤ 60 caractères, description ≤ 155, mot-clé cible présent).
    """
    description = (meta_description or "").strip()
    if len(description) > MAX_META_LEN:
        description = enforce_max_chars(description, MAX_META_LEN)
    return {
        "page_title": enforce_max_chars(seo_title, MAX_TITLE_LEN, strip_dangling=True),
        # La description garde sa ponctuation finale (enforce_max_chars la
        # retirerait) tant qu'elle tient dans la limite.
        "page_description": description,
    }


def _surerank_route() -> str:
    return f"{WP_URL}/wp-json/surerank/v1/post/seo-settings"


def _write_surerank_meta_legacy(post_id: int, seo_title: str, meta_description: str) -> bool:
    """Ancien chemin (meta _surerank_meta via wp/v2) : repli si la route
    SureRank officielle est absente (plugin ancien ou non installé)."""
    try:
        current: dict = {}
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
            params={"context": "edit", "_fields": "meta"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code == 200:
            existing = res.json().get("meta", {}).get("_surerank_meta")
            if isinstance(existing, dict):
                current = existing
        merged = {**current, **build_surerank_meta(seo_title, meta_description)}
        res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
            json={"meta": {"_surerank_meta": merged}},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code == 200:
            written = res.json().get("meta", {}).get("_surerank_meta", {})
            ok = isinstance(written, dict) and written.get("page_title") == merged["page_title"]
            print(f"    [SureRank] Meta SEO {'écrite (ancien chemin)' if ok else 'non confirmée'} pour l'article {post_id}.")
            return ok
        print(f"    [SureRank] Écriture meta refusée ({res.status_code}) pour l'article {post_id}.")
    except Exception as e:
        print(f"    [SureRank] Erreur écriture meta article {post_id} : {e}")
    return False


def write_surerank_meta(
    post_id: int,
    seo_title: str,
    meta_description: str,
    focus_keyword: str = "",
) -> bool:
    """Écrit titre/description SEO via la route officielle SureRank.

    La meta _surerank_meta n'est pas exposée en écriture par wp/v2 : l'ancien
    chemin répondait 200 sans rien persister (« non confirmée » sur les
    articles du 19/12/2026, description régénérée par le gabarit global qui
    colle le nom du site). La route /surerank/v1/post/seo-settings (POST
    {post_id, metaData}) est le chemin du plugin ; la confirmation se fait
    par relecture GET de la même route. Repli sur l'ancien chemin si la
    route est absente (404). Ne bloque jamais la publication.
    """
    meta_data = build_surerank_meta(seo_title, meta_description)
    if focus_keyword:
        meta_data["focus_keyword"] = focus_keyword
    try:
        res = requests.post(
            _surerank_route(),
            json={"post_id": post_id, "metaData": meta_data},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if res.status_code == 404:
            return _write_surerank_meta_legacy(post_id, seo_title, meta_description)
        if res.status_code != 200:
            print(f"    [SureRank] Route officielle refusée ({res.status_code}) pour l'article {post_id}, repli ancien chemin.")
            return _write_surerank_meta_legacy(post_id, seo_title, meta_description)
        try:
            body = res.json()
        except Exception:
            body = {}
        if isinstance(body, dict) and body.get("success") is False:
            print(f"    [SureRank] Écriture refusée pour l'article {post_id} : {str(body.get('message') or body)[:160]}")
            return _write_surerank_meta_legacy(post_id, seo_title, meta_description)
        check = requests.get(
            _surerank_route(),
            params={"post_id": post_id, "post_type": "post"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if check.status_code == 200:
            data = (check.json().get("data") or {}) if isinstance(check.json(), dict) else {}

            def _norm(value: str) -> str:
                return re.sub(r"\s+", " ", _html.unescape(str(value or ""))).strip()

            ok = (
                _norm(data.get("page_title")) == _norm(meta_data["page_title"])
                and _norm(data.get("page_description")) == _norm(meta_data["page_description"])
            )
            print(
                f"    [SureRank] Meta SEO {'écrite et relue' if ok else 'écrite mais relecture différente'} "
                f"pour l'article {post_id}."
            )
            return ok
        print(f"    [SureRank] Écriture acceptée, relecture impossible ({check.status_code}) pour l'article {post_id}.")
        return False
    except Exception as e:
        print(f"    [SureRank] Erreur écriture meta article {post_id} : {e}")
    return False


FD_BEST_START = "<!-- FD-BEST-START -->"
FD_BEST_END = "<!-- FD-BEST-END -->"
FD_BEST_MAX_CARDS = 4
FD_BEST_SCAN = 12


def _surerank_score(post_id: int) -> float | None:
    """Note SureRank d'un article si la route l'expose, sinon None."""
    try:
        res = requests.get(
            _surerank_route(),
            params={"post_id": post_id, "post_type": "post"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code != 200:
            return None
        data = (res.json().get("data") or {}) if isinstance(res.json(), dict) else {}
        for key in ("score", "seo_score", "overall_score", "surerank_score"):
            value = data.get(key)
            if isinstance(value, (int, float)):
                return float(value)
        return None
    except Exception:
        return None


def _note_qualite_article(post: dict) -> float:
    """Note qualité de repli, sur les critères que SureRank contrôle.

    Utilisée seulement si la note SureRank n'est pas exposée par la
    route : titre 40-70 caractères, meta présente, mot-clé dans le
    titre, longueur >= 420 mots, image à la une, lien interne, FAQ.
    """
    title = BeautifulSoup(
        str((post.get("title") or {}).get("rendered") or ""), "html.parser"
    ).get_text().strip()
    content = str((post.get("content") or {}).get("rendered") or "")
    excerpt = BeautifulSoup(
        str((post.get("excerpt") or {}).get("rendered") or ""), "html.parser"
    ).get_text().strip()
    score = 0.0
    if 40 <= len(title) <= 70:
        score += 20
    elif title:
        score += 10
    if 120 <= len(excerpt) <= 160:
        score += 20
    elif excerpt:
        score += 10
    if count_html_words(content) >= MIN_ARTICLE_WORDS:
        score += 20
    if post.get("featured_media"):
        score += 15
    if "actutv09.fr" in content:
        score += 15
    if "FAQPage" in content or "Questions fréquentes" in content:
        score += 10
    return score


def _fd_best_card(post: dict, note: float) -> str:
    title = BeautifulSoup(
        str((post.get("title") or {}).get("rendered") or ""), "html.parser"
    ).get_text().strip()
    link = post.get("link") or "#"
    image = ""
    embedded = (post.get("_embedded") or {}).get("wp:featuredmedia") or []
    if embedded:
        image = embedded[0].get("source_url") or ""
    img_html = (
        f'<img src="{image}" alt="{title}" loading="lazy" '
        'style="width:100%;height:180px;object-fit:cover;border-radius:8px 8px 0 0;">'
        if image
        else ""
    )
    return (
        '<div style="flex:1 1 220px;max-width:280px;border:1px solid #e5e7eb;'
        'border-radius:8px;overflow:hidden;background:#fff;">'
        f'<a href="{link}" style="text-decoration:none;color:inherit;">{img_html}'
        f'<div style="padding:12px;"><strong>{title}</strong></div></a></div>'
    )


def refresh_fd_best_rated() -> bool:
    """Rafraîchit le bloc « Faits divers » de l'accueil, trié par note.

    Demande du 21/12/2026 : les faits divers les mieux notés en avant.
    Lit les derniers faits divers, prend la note SureRank quand la
    route l'expose (sinon la note qualité de repli, journalisée),
    trie, et réécrit le bloc entre les marqueurs FD-BEST de la page
    d'accueil. Ne bloque jamais la publication.
    """
    try:
        fd_id = get_or_create_category("Faits divers")
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={
                "categories": fd_id,
                "per_page": FD_BEST_SCAN,
                "_embed": "wp:featuredmedia",
                "_fields": "id,title,link,date,featured_media,excerpt,content,_links,_embedded",
            },
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if res.status_code != 200 or not res.json():
            print("    [Faits divers] Aucun article à classer.")
            return False
        notes = []
        surerank_used = 0
        for post in res.json():
            note = _surerank_score(int(post["id"]))
            if note is None:
                note = _note_qualite_article(post)
            else:
                surerank_used += 1
            notes.append((note, str(post.get("date") or ""), post))
        notes.sort(key=lambda item: (item[0], item[1]), reverse=True)
        cards = "".join(
            _fd_best_card(post, note) for note, _date, post in notes[:FD_BEST_MAX_CARDS]
        )
        block = (
            f"{FD_BEST_START}"
            '<div style="display:flex;flex-wrap:wrap;gap:16px;justify-content:center;">'
            f"{cards}</div>{FD_BEST_END}"
        )
        page_res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/pages/891",
            params={"context": "edit", "_fields": "content"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if page_res.status_code != 200:
            print(f"    [Faits divers] Page d'accueil illisible ({page_res.status_code}).")
            return False
        raw = str(((page_res.json().get("content") or {}).get("raw")) or "")
        if FD_BEST_START not in raw or FD_BEST_END not in raw:
            print("    [Faits divers] Marqueurs FD-BEST absents de l'accueil, bloc non posé.")
            return False
        new_raw = re.sub(
            re.escape(FD_BEST_START) + r".*?" + re.escape(FD_BEST_END),
            block,
            raw,
            flags=re.DOTALL,
        )
        if new_raw == raw:
            print("    [Faits divers] Bloc déjà à jour.")
            return True
        upd = requests.post(
            f"{WP_URL}/wp-json/wp/v2/pages/891",
            json={"content": new_raw},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if upd.status_code != 200:
            print(f"    [Faits divers] Mise à jour accueil refusée ({upd.status_code}).")
            return False
        check = requests.get(
            f"{WP_URL}/wp-json/wp/v2/pages/891",
            params={"context": "edit", "_fields": "content"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        ok = check.status_code == 200 and block in str(
            ((check.json().get("content") or {}).get("raw")) or ""
        )
        source = "SureRank" if surerank_used else "qualité (repli)"
        print(
            f"    [Faits divers] Bloc accueil {'rafraîchi' if ok else 'non confirmé'} "
            f"(notes {source}, top {notes[0][0]:.0f}/100)."
        )
        return ok
    except Exception as e:
        print(f"    [Faits divers] Erreur rafraîchissement bloc : {e}")
        return False



def check_wp_api_health() -> tuple[bool, str]:
    """Vérifie que l'API REST WordPress répond (200 sur /wp-json/).

    Sans elle, le bot ne peut ni vérifier les doublons ni publier : mieux vaut
    le signaler franchement à brainbot que terminer en « succès » silencieux.

    Réessais : les runners GitHub subissent des timeouts de connexion
    transitoires vers l'hébergement (prouvé le 20/12 : run de 13:00 annulé
    sur ConnectTimeout alors que le site répondait). 7 tentatives avec
    attentes progressives 5/10/20/40/80/120 s sur les erreurs réseau et
    les 5xx (fenêtre ~6 min : le 20/12 à 15:00, les 4 tentatives de la
    première version ont toutes échoué sur AutoDetails, l'hébergement
    étant resté injoignable depuis GitHub plus de 75 s) ; les 4xx sont
    définitifs, sans réessai.
    """
    delais = (5, 10, 20, 40, 80, 120)
    derniere_erreur = "erreur_reseau: aucune tentative"
    for tentative in range(1, 8):
        try:
            res = requests.get(f"{WP_URL}/wp-json/", headers=HEADERS_WP, timeout=15)
            if res.status_code == 200:
                return True, "ok"
            derniere_erreur = f"http_{res.status_code}"
            if res.status_code < 500:
                return False, derniere_erreur
        except Exception as e:
            derniere_erreur = f"erreur_reseau: {e}"
        if tentative < 7:
            print(
                f"[Santé WP] Tentative {tentative}/7 échouée ({derniere_erreur}), "
                f"réessai dans {delais[tentative - 1]} s..."
            )
            time.sleep(delais[tentative - 1])
    return False, derniere_erreur


def count_posts_since(since_iso: str, category_id: int | None = None) -> int | None:
    """Nombre d'articles publiés depuis since_iso, ou None si l'API ne répond pas.

    None = quota inconnu : l'appelant ne doit pas publier (fail-closed),
    sinon un run répété pourrait créer des doublons.
    """
    params: dict[str, object] = {
        "after": since_iso,
        "per_page": 100,
        "status": "publish",
        "_fields": "id",
    }
    if category_id is not None:
        params["categories"] = category_id
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params=params,
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code == 200 and isinstance(res.json(), list):
            return len(res.json())
        print(f"    [Avertissement quota] Statut {res.status_code}")
    except Exception as e:
        print(f"    [Avertissement quota] {e}")
    return None


def count_today_publications(since_iso: str) -> dict | None:
    """Publications du jour (Paris) lues dans WordPress, ou None si illisible.

    Compte toutes les publications depuis minuit Paris, réparties Monde /
    non-Monde. None = compteur inconnu : l'appelant ne doit pas publier
    (fail-closed), y compris si la catégorie Monde est introuvable ou si
    la réponse est malformée.
    """
    try:
        cat_res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/categories",
            params={"per_page": 100, "_fields": "id,name"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if cat_res.status_code != 200 or not isinstance(cat_res.json(), list):
            print(f"    [Avertissement quota] Catégories statut {cat_res.status_code}")
            return None
        monde_id = next(
            (
                c["id"]
                for c in cat_res.json()
                if isinstance(c, dict)
                and normalize_text(str(c.get("name", ""))) == "monde"
                and isinstance(c.get("id"), int)
            ),
            None,
        )
        if monde_id is None:
            print("    [Avertissement quota] Catégorie Monde introuvable")
            return None
        fd_id = next(
            (
                c["id"]
                for c in cat_res.json()
                if isinstance(c, dict)
                and normalize_text(str(c.get("name", ""))) == "faits divers"
                and isinstance(c.get("id"), int)
            ),
            None,
        )
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={
                "after": since_iso,
                "per_page": 100,
                "status": "publish",
                "_fields": "id,categories",
            },
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code != 200 or not isinstance(res.json(), list):
            print(f"    [Avertissement quota] Statut {res.status_code}")
            return None
        monde = 0
        faits_divers = 0
        for post in res.json():
            if not isinstance(post, dict) or not isinstance(
                post.get("categories"), list
            ):
                print("    [Avertissement quota] Réponse articles malformée")
                return None
            if monde_id in post["categories"]:
                monde += 1
            if fd_id is not None and fd_id in post["categories"]:
                faits_divers += 1
        total = len(res.json())
        return {
            "total": total,
            "monde": monde,
            "non_monde": total - monde,
            "faits_divers": faits_divers,
        }
    except Exception as e:
        print(f"    [Avertissement quota] {e}")
        return None


def publication_autorisee(counts: dict | None, is_monde: bool) -> bool:
    """Vrai seulement si le plafond dur laisse une place à cette catégorie."""
    if not isinstance(counts, dict):
        return False
    try:
        total = int(counts["total"])
        monde = int(counts["monde"])
        non_monde = int(counts["non_monde"])
    except (KeyError, TypeError, ValueError):
        return False
    if total >= DAILY_TOTAL_MAX:
        return False
    if is_monde:
        return monde < MONDE_DAILY_TARGET
    return non_monde < NON_MONDE_DAILY_MAX


def _orchestrator_headers() -> dict[str, str]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if BRAINBOT_BOT_TOKEN:
        # Token par bot : seul moyen d'obtenir les clés du coffre brainbot
        # (le secret partagé y est refusé par conception). Brainbot
        # l'accepte aussi sur report/commandes/événements du bot actu.
        headers["X-Bot-Token"] = BRAINBOT_BOT_TOKEN
    if ORCHESTRATOR_SECRET:
        headers["Authorization"] = f"Bearer {ORCHESTRATOR_SECRET}"
        headers["X-Orchestrator-Secret"] = ORCHESTRATOR_SECRET
    return headers


def is_bot_active_in_orchestrator() -> bool | None:
    """Vérifie si le bot est marqué actif dans BrainBot (None si non joignable)."""
    if not BRAINBOT_URL:
        return None
    try:
        resp = requests.get(
            f"{BRAINBOT_URL}/api/bots/{BRAINBOT_BOT_KEY}/detail",
            headers=_orchestrator_headers(),
            timeout=10,
        )
        if resp.status_code == 200:
            data = resp.json()
            state = data.get("state") or {}
            if "active" in state:
                return bool(state["active"])
    except Exception:
        pass
    return None


def request_key_from_orchestrator(provider: str, fallback_key: str = "") -> str:
    """Récupère une clé API dans le stock central de BrainBot, avec repli sur l'env local."""
    if BRAINBOT_URL:
        try:
            resp = requests.get(
                f"{BRAINBOT_URL}/api/bots/request-key",
                params={"provider": provider, "bot": BRAINBOT_BOT_KEY},
                headers=_orchestrator_headers(),
                timeout=15,
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "ok" and data.get("key"):
                    print(f"    [Orchestrateur] Clé '{provider}' récupérée depuis BrainBot.")
                    return str(data["key"]).strip()
        except Exception as exc:
            print(f"    [Avertissement Orchestrateur] Impossible de récupérer clé '{provider}' : {exc}")
    return (fallback_key or "").strip()


def poll_orchestrator_commands() -> list[dict]:
    """Récupère les ordres en attente envoyés par BrainBot à ActuTV."""
    if not BRAINBOT_URL:
        return []
    try:
        resp = requests.get(
            f"{BRAINBOT_URL}/api/bots/{BRAINBOT_BOT_KEY}/commands",
            headers=_orchestrator_headers(),
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            cmds = data.get("commands") or []
            if cmds:
                print(f"    [Orchestrateur] {len(cmds)} ordre(s) reçu(s) pour {BRAINBOT_BOT_KEY}.")
            return cmds
    except Exception as exc:
        print(f"    [Avertissement Orchestrateur] Poll commandes échoué : {exc}")
    return []


def report_to_orchestrator(
    status: str,
    message: str,
    details: dict | None = None,
) -> None:
    """Envoie le rapport d'exécution du bot vers brainbot (si configuré)."""
    if not BRAINBOT_URL:
        print("    [Orchestrateur] BRAINBOT_URL non défini, envoi ignoré.")
        return

    report_path = BRAINBOT_REPORT_PATH if BRAINBOT_REPORT_PATH.startswith("/") else f"/{BRAINBOT_REPORT_PATH}"
    target_url = f"{BRAINBOT_URL}{report_path}"

    merged_details = dict(details or {})
    if "articles" in merged_details and isinstance(merged_details["articles"], list):
        merged_details.setdefault("published_articles", merged_details["articles"])

    payload = {
        "bot": BOT_NAME,
        "status": status,
        "message": message,
        "details": merged_details,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    try:
        resp = requests.post(
            target_url,
            json=payload,
            headers=_orchestrator_headers(),
            timeout=20,
        )
        print(f"    [Orchestrateur] Rapport envoyé ({status}) -> HTTP {resp.status_code}")
    except Exception as exc:
        print(f"    [Avertissement Orchestrateur] Échec envoi vers {target_url} : {exc}")


def normalize_text(text: str) -> str:
    """Minuscules et suppression des accents pour les comparaisons."""
    decomposed = unicodedata.normalize("NFD", (text or "").lower())
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", without_accents).strip()


_EN_TITLE_WORDS = {
    "the", "with", "without", "and", "for", "from", "after", "before",
    "over", "under", "about", "into", "their", "they", "this", "that",
    "overwhelms", "unsolicited", "advice", "parents", "social", "media",
    "says", "said", "new", "first", "more", "than", "will", "has", "have",
    "are", "was", "were", "been", "being", "against", "between", "through",
}
_FR_TITLE_WORDS = {
    "le", "la", "les", "de", "des", "du", "un", "une", "et", "en", "au",
    "aux", "pour", "avec", "sans", "sur", "dans", "par", "est", "sont",
    "apres", "avant", "chez", "entre", "contre", "plus", "moins",
}


def titre_est_anglais(title: str) -> bool:
    """Fail-closed : True si le titre semble anglais / non francais.

    Incident 27/12/2026 : titre Monde 100 % anglais publie avec chapo
    francais. On refuse si au moins 2 mots anglais frequents et aucun
    marqueur francais, ou si les mots anglais dominent largement.
    Les noms propres seuls (sans marqueur) ne bloquent pas.
    """
    words = re.findall(r"[a-z']+", normalize_text(title))
    if len(words) < 3:
        return False
    en = sum(1 for w in words if w in _EN_TITLE_WORDS)
    fr = sum(1 for w in words if w in _FR_TITLE_WORDS)
    if en >= 2 and fr == 0:
        return True
    return en >= 3 and en > 2 * fr



def clean_source_title(raw_title: str) -> str:
    """Supprime le nom du média source après le dernier séparateur."""
    title = BeautifulSoup(raw_title or "", "html.parser").get_text().strip()
    title = re.sub(r"\s+", " ", title)
    title = re.sub(r"\s+[-|–—]\s+[^-|–—]{2,45}$", "", title)
    return title.strip()


_DANGLING_TITLE_WORDS = {
    "de", "du", "des", "à", "au", "aux", "en", "le", "la", "les", "un",
    "une", "et", "ou", "pour", "sur", "dans", "par", "avec", "sans",
    "chez", "vers", "sous", "entre", "qui", "que", "dont", "où", "est",
    "sont", "se", "sa", "son", "ses", "ce", "cette", "ces", "leur",
    "leurs", "plus", "très", "aussi", "comme", "mais", "donc", "car",
}


def _strip_dangling_title_words(title: str) -> str:
    """Retire les mots de liaison finaux d'un titre amputé (« …3 100 km de »).

    La coupe à la limite de caractères laissait des titres terminés par
    « de », « en », « pour », « des »… (constaté en production le
    22/12/2026 sur l'article vedette et plusieurs articles récents).
    """
    result = (title or "").strip(" -–—|:;,.")
    while result:
        last = result.rsplit(" ", 1)[-1].strip(" -–—|:;,.").lower()
        if last not in _DANGLING_TITLE_WORDS or " " not in result:
            break
        result = result.rsplit(" ", 1)[0].strip(" -–—|:;,.")
    return result


def enforce_max_chars(text: str, max_len: int = MAX_TITLE_LEN, strip_dangling: bool = False) -> str:
    """Garantit strictement une longueur <= max_len caractères (espaces inclus)."""
    cleaned = BeautifulSoup(text or "", "html.parser").get_text()
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—|:;,.")
    if len(cleaned) <= max_len:
        return _strip_dangling_title_words(cleaned) if strip_dangling else cleaned

    cut = cleaned[:max_len].rstrip()
    last_space = cut.rfind(" ")
    if last_space >= int(max_len * 0.6):
        cut = cut[:last_space].rstrip(" -–—|:;,.")
    result = cut[:max_len].strip(" -–—|:;,.")
    if len(result) > max_len:
        result = cleaned[:max_len].strip()
    return _strip_dangling_title_words(result) if strip_dangling else result


def format_seo_title(raw_text: str, max_len: int = TARGET_TITLE_MAX) -> str:
    """Nettoie un titre SEO naturel et applique une limite stricte (<= 58 car. par défaut)."""
    cleaned = clean_source_title(raw_text)
    cleaned = cleaned.replace('"', "").replace("«", "").replace("»", "").strip()
    formatted = enforce_max_chars(cleaned, max_len, strip_dangling=True)
    if formatted:
        return formatted[0].upper() + formatted[1:]
    return ""


def format_meta_description(raw_text: str, fallback_title: str, max_len: int = MAX_META_LEN) -> str:
    """Formate une méta-description propre et bornée sans tronquer un mot."""
    cleaned = BeautifulSoup(raw_text or "", "html.parser").get_text()
    cleaned = re.sub(r"\s+", " ", cleaned).replace('"', "").strip()
    if len(cleaned) < 110:
        suffix = (
            " Suivez l'actualité de l'Ariège et du bassin pyrénéen sur Actu TV 09."
            if "ariege" not in normalize_text(cleaned) and "pyrenees" not in normalize_text(cleaned)
            else " Retrouvez tous les détails et enjeux locaux sur Actu TV 09."
        )
        cleaned = f"{cleaned}{suffix}".strip() if cleaned else (
            f"Retrouvez l'essentiel sur {fallback_title} en Ariège et en Midi-Pyrénées sur Actu TV 09."
        )
    result = enforce_max_chars(cleaned, max_len)
    # enforce_max_chars retire la ponctuation finale : sans point final,
    # _meta_description_defectueuse juge la méta défectueuse et le
    # backfill la réécrit à chaque run sans jamais converger (CI rouge
    # du 19/12/2026, test_backfill_metas).
    if result and result[-1] not in ".!?":
        result = (result[: max_len - 1].rstrip(" -–—|:;,.") + ".") if len(result) >= max_len else result + "."
    return result


def sanitize_tags(raw_tags: list, is_world: bool = False) -> list[str]:
    """Filtre et normalise les mots-clés / tags SEO (courts, propres, sans doublons)."""
    cleaned_list: list[str] = []
    seen = set()
    candidates = raw_tags if isinstance(raw_tags, list) else []

    for t in candidates:
        if not isinstance(t, str):
            continue
        item = re.sub(r"\s+", " ", BeautifulSoup(t, "html.parser").get_text()).strip(" -–—.,;:")
        if not item or len(item) < 2 or len(item) > 32:
            continue
        norm = normalize_text(item)
        if norm in seen:
            continue
        seen.add(norm)
        cleaned_list.append(item)
        if len(cleaned_list) >= 5:
            break

    if not cleaned_list:
        cleaned_list = (
            ["Monde", "Actualité internationale", "Géopolitique"]
            if is_world
            else ["Ariège", "Midi-Pyrénées", "Pyrénées", "Actualité locale"]
        )
    return cleaned_list


def count_html_words(html_content: str) -> int:
    """Compte le nombre de mots utiles dans un contenu HTML."""
    plain = BeautifulSoup(html_content or "", "html.parser").get_text(" ", strip=True)
    words = [w for w in re.split(r"\s+", plain) if len(w) >= 2]
    return len(words)


# Phrases méta par lesquelles une génération trop pauvre en faits atteint
# le seuil de mots sans rien raconter (constat du 21/12/2026 : les articles
# 3928 et 3916 publiés ce matin-là enchaînent « les éléments fournis ne
# précisent pas… », « aucune autre information… »). Deux occurrences
# peuvent relever d'une prudence légitime ; à partir de trois, l'article
# est du remplissage et il est rejeté plutôt que publié.
_PHRASES_REMPLISSAGE = (
    "elements fournis",
    "informations fournies",
    "elements d'information",
    "elements disponibles",
    "informations disponibles",
    "n'est pas precise",
    "ne sont pas precises",
    "n'est pas detaille",
    "ne sont pas detailles",
    "ne sont pas communiquees",
    "ne sont pas mentionnes",
    "aucune autre information",
    "il n'est pas possible de savoir",
    "n'est pas fourni de detail",
    "aucune autre precision",
)
SEUIL_REMPLISSAGE = 3


def compter_phrases_remplissage(html_content: str) -> int:
    """Compte les phrases méta de remplissage dans un contenu HTML."""
    plain = normalize_text(
        BeautifulSoup(html_content or "", "html.parser").get_text(" ", strip=True)
    )
    return sum(plain.count(phrase) for phrase in _PHRASES_REMPLISSAGE)

# --- Anti-plagiat : reformulation originale stricte (26/12/2026) --------
# Le prompt impose de ne reprendre aucune suite de plus de 6 mots de la
# source, mais une consigne ne suffit pas : un modèle peut recopier une
# phrase entière sans le signaler. Avant publication, l'article généré
# (titre + méta + corps, FAQ comprise quand il y en a une) est donc
# comparé au texte source effectivement fourni au modèle (titre source +
# résumé RSS + extrait de page récupéré) par n-grammes de mots
# normalisés (minuscules, sans accents ni ponctuation : recopier en
# changeant la casse ou les accents ne contourne pas le contrôle).
# Blocage fail-closed, après une relance de réécriture unique, si :
#   - la plus longue suite de mots commune dépasse 12 mots (une phrase
#     source recopiée ; seule une citation courte entre guillemets,
#     12 mots maximum, est exclue du contrôle) ; ou
#   - au moins 2 suites distinctes d'au moins 10 mots sont communes
#     (deux coïncidences génériques de cette longueur sont improbables) ;
#   - plus de 4 % des mots de l'article sont couverts par des
#     7-grammes présents dans la source (copie diffuse par morceaux).
# Une suite générique isolée (« les pompiers sont intervenus sur les
# lieux ») reste tolérée : les seuils visent la copie, pas les
# tournures banales ni les noms propres, dates et chiffres isolés.
# Si le texte source fourni au modèle est trop court pour juger
# (résumé RSS seul, extraction de page en échec), le contrôle est
# déclaré limité dans les logs et ne bloque pas : il porte sur ce que
# le modèle a vu, qui est la surface de copie réelle.
PLAGIAT_NGRAM_MOTS = 7
PLAGIAT_SUITE_MAX_MOTS = 12
PLAGIAT_SUITE_LONGUE_MOTS = 10
PLAGIAT_SUITES_LONGUES_MAX = 1
PLAGIAT_PART_MAX = 0.04
PLAGIAT_CITATION_MAX_MOTS = 12
PLAGIAT_SOURCE_MIN_MOTS = 30


def _tokens_comparaison(texte: str) -> list[str]:
    """Mots normalisés pour comparaison (accents/casse/ponctuation ôtés)."""
    return re.findall(r"[a-z0-9]+", normalize_text(texte or ""))


def _sans_citations_courtes(texte: str) -> str:
    """Retire les citations entre guillemets de 12 mots maximum.

    C'est la seule reprise littérale autorisée par le prompt, à
    condition d'être attribuée nommément à la personne citée. Une
    citation plus longue reste dans le texte comparé et fera dépasser
    le seuil de suite commune.
    """

    def _remplacer(match: re.Match) -> str:
        contenu = match.group(1)
        if len(_tokens_comparaison(contenu)) <= PLAGIAT_CITATION_MAX_MOTS:
            return " "
        return match.group(0)

    texte = re.sub(r"«([^»]{1,400})»", _remplacer, texte or "")
    texte = re.sub(r"[“\"]([^”\"]{1,400})[”\"]", _remplacer, texte)
    return texte


def _texte_article_comparable(html_ou_texte: str) -> str:
    """Texte comparable d'un article : sans balises, sans le bloc de
    maillage interne (« À lire aussi », titres de nos propres articles),
    sans scripts, sans citations courtes entre guillemets."""
    soup = BeautifulSoup(html_ou_texte or "", "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    for blockquote in soup.find_all("blockquote"):
        if "lire aussi" in normalize_text(blockquote.get_text(" ", strip=True)):
            blockquote.decompose()
    return _sans_citations_courtes(soup.get_text(" ", strip=True))


def _ngrammes(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    if n <= 0 or len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def _plus_longue_suite_commune(article: list[str], source: list[str]) -> int:
    """Longueur (en mots) de la plus longue suite commune exacte."""
    borne = min(len(article), len(source))
    if not borne:
        return 0
    bas, haut = 0, borne + 1  # bas = longueur commune prouvée, haut = exclue
    while bas + 1 < haut:
        milieu = (bas + haut) // 2
        if _ngrammes(article, milieu) & _ngrammes(source, milieu):
            bas = milieu
        else:
            haut = milieu
    return bas


def _segments_communs(article: list[str], source: list[str], n: int) -> list[tuple[int, int]]:
    """Segments (début, fin exclue) de l'article présents tels quels
    dans la source, pour des suites d'au moins n mots. Deux débuts
    consécutifs prolongent le même segment ; un trou en ouvre un autre."""
    source_ngrammes = _ngrammes(source, n)
    segments: list[tuple[int, int]] = []
    debut = None
    dernier_debut = None
    for i in range(max(0, len(article) - n + 1)):
        if tuple(article[i : i + n]) not in source_ngrammes:
            continue
        if debut is None:
            debut = dernier_debut = i
        elif i == dernier_debut + 1:
            dernier_debut = i
        else:
            segments.append((debut, dernier_debut + n))
            debut = dernier_debut = i
    if debut is not None:
        segments.append((debut, dernier_debut + n))
    return segments


def evaluer_similarite_source(texte_article: str, texte_source: str) -> dict:
    """Compare l'article généré au texte source fourni au modèle.

    Retourne les métriques et le verdict : ``bloque`` vrai si un seuil
    est dépassé (voir constantes ci-dessus), ``controle_limite`` vrai
    si la source est trop courte pour juger. ``sequences`` liste les
    suites recopiées les plus longues, pour la relance de réécriture.
    """
    article = _tokens_comparaison(_texte_article_comparable(texte_article))
    source = _tokens_comparaison(texte_source)
    metriques = {
        "bloque": False,
        "controle_limite": len(source) < PLAGIAT_SOURCE_MIN_MOTS,
        "mots_article": len(article),
        "mots_source": len(source),
        "plus_longue_suite": 0,
        "suites_longues": 0,
        "part_recopiee": 0.0,
        "sequences": [],
    }
    if metriques["controle_limite"] or not article:
        return metriques

    metriques["plus_longue_suite"] = _plus_longue_suite_commune(article, source)
    metriques["suites_longues"] = len(
        _segments_communs(article, source, PLAGIAT_SUITE_LONGUE_MOTS)
    )
    source_ngrammes = _ngrammes(source, PLAGIAT_NGRAM_MOTS)
    couverts: set[int] = set()
    for i in range(max(0, len(article) - PLAGIAT_NGRAM_MOTS + 1)):
        if tuple(article[i : i + PLAGIAT_NGRAM_MOTS]) in source_ngrammes:
            couverts.update(range(i, i + PLAGIAT_NGRAM_MOTS))
    metriques["part_recopiee"] = len(couverts) / len(article) if article else 0.0
    segments = _segments_communs(article, source, PLAGIAT_NGRAM_MOTS)
    segments.sort(key=lambda s: s[1] - s[0], reverse=True)
    metriques["sequences"] = [
        " ".join(article[debut:fin]) for debut, fin in segments[:3]
    ]
    # La part recopiée n'est significative que sur un article développé ;
    # sur un texte court (FAQ seule), seules les suites comptent.
    part_bloquante = (
        len(article) >= 100 and metriques["part_recopiee"] > PLAGIAT_PART_MAX
    )
    metriques["bloque"] = bool(
        metriques["plus_longue_suite"] > PLAGIAT_SUITE_MAX_MOTS
        or metriques["suites_longues"] > PLAGIAT_SUITES_LONGUES_MAX
        or part_bloquante
    )
    return metriques


def _resume_similarite(metriques: dict) -> str:
    if metriques.get("controle_limite"):
        return (
            f"source trop courte pour juger ({metriques.get('mots_source', 0)} mots), "
            "contrôle limité au texte fourni au modèle"
        )
    return (
        f"plus longue suite commune {metriques['plus_longue_suite']} mots "
        f"(max {PLAGIAT_SUITE_MAX_MOTS}), "
        f"{metriques['suites_longues']} suite(s) d'au moins "
        f"{PLAGIAT_SUITE_LONGUE_MOTS} mots (max {PLAGIAT_SUITES_LONGUES_MAX}), "
        f"part recopiée {metriques['part_recopiee'] * 100:.1f} % "
        f"(max {PLAGIAT_PART_MAX * 100:.0f} %)"
    )


def _message_rejet_plagiat(metriques: dict) -> str:
    return (
        "Article rejeté par le contrôle anti-plagiat (fail-closed, "
        f"publication bloquée) : {_resume_similarite(metriques)}."
    )


def _consigne_relance_plagiat(metriques: dict) -> str:
    sequences = "\n".join(
        f"  - « {sequence} »" for sequence in metriques.get("sequences", [])
    )
    return (
        "\n\nIMPORTANT ANTI-PLAGIAT : ta première version a été rejetée par le "
        "contrôle automatique de similarité avec la source "
        f"({_resume_similarite(metriques)}). Suites recopiées détectées :\n"
        f"{sequences}\n"
        "Réécris l'article complet à partir des seuls faits, avec une "
        "structure et un angle différents de la source et des phrases "
        "entièrement nouvelles : aucune suite de plus de 6 mots consécutifs "
        "de la source, pas même les passages ci-dessus reformulés de près. "
        "Seule exception : une citation de 12 mots maximum entre guillemets, "
        "attribuée nommément à la personne qui l'a prononcée. Garde la "
        "longueur demandée sans inventer aucun fait."
    )


def dedupe_paragraphs(html_content: str) -> str:
    """Supprime les paragraphes répétés mot pour mot (texte normalisé).

    Le 21/12/2026, l'article 3964 est sorti avec un paragraphe dupliqué
    à l'identique : le modèle avait répété un bloc, et aucun contrôle ne
    le voyait. On garde la première occurrence, on retire les suivantes.
    Les paragraphes courts (< 40 caractères normalisés) sont épargnés :
    une phrase courte peut légitimement revenir.
    """
    soup = BeautifulSoup(html_content or "", "html.parser")
    seen: list[set[str]] = []
    removed = 0
    for p in soup.find_all("p"):
        key = normalize_text(p.get_text(" ", strip=True))
        if len(key) < 40:
            continue
        tokens = set(key.split())
        # Quasi-doublon (audit 23/12) : même paragraphe à quelques mots près.
        if any(tokens and len(tokens & old) / min(len(tokens), len(old)) >= 0.85 for old in seen):
            p.decompose()
            removed += 1
        else:
            seen.append(tokens)
    if removed:
        print(f"    [Anti-doublon] {removed} paragraphe(s) dupliqué(s) retiré(s).")
    return str(soup)


_MOTS_PENDANTS = {"la","le","les","de","du","des","en","a","au","aux","pour","par","sur","et","qui","que","dans","avec","chez","sous","entre","vers","un","une"}


def intro_tronquee(html_content: str) -> bool:
    """Intro coupée en pleine phrase (« qui souligne la. », audit 23/12)."""
    soup = BeautifulSoup(html_content or "", "html.parser")
    first = soup.find("p")
    if not first:
        return True
    text = first.get_text(" ", strip=True)
    words = re.split(r"[^a-z0-9]+", normalize_text(text))
    words = [w for w in words if w]
    if len(words) < 8:
        return True
    return words[-1] in _MOTS_PENDANTS


def ensure_seo_structure_and_keyword(
    html_content: str,
    focus_keyword: str,
    meta_description: str,
    site_url: str,
    recent_posts: list[dict],
) -> str:
    """Vérifie/renforce la présence du mot-clé principal dans l'intro, les H2 et le maillage interne."""
    content = dedupe_paragraphs((html_content or "").strip())
    kw = (focus_keyword or "").strip()
    kw_norm = normalize_text(kw)
    body_norm = normalize_text(BeautifulSoup(content, "html.parser").get_text(" ", strip=True))

    if kw and kw_norm and kw_norm not in body_norm:
        intro_boost = f"<p><strong>{kw} :</strong> {meta_description}</p>"
        content = f"{intro_boost}\n{content}"

    if kw and "<h2" not in content.lower():
        content = f"{content}\n<h2>Ce qu'il faut retenir sur {kw}</h2>\n<p>{meta_description}</p>"

    # Maillage interne : le bloc « À lire aussi » va au MILIEU de
    # l'article (après le paragraphe le plus proche de la moitié),
    # pas en fin — un lien en fin d'article est rarement lu/cliqué.
    existing = re.search(r"<blockquote>\s*<em>\s*À lire aussi.*?</blockquote>", content, flags=re.IGNORECASE | re.DOTALL)
    if existing:
        block = existing.group(0)
        content = (content[: existing.start()] + content[existing.end():]).strip()
    elif recent_posts:
        chosen = _best_internal_link(recent_posts, f"{kw} {meta_description}") or recent_posts[0]
        block = (
            f'<blockquote><em>À lire aussi : <a href="{chosen["link"]}">{chosen["title"]}</a></em></blockquote>'
        )
    else:
        block = (
            f'<blockquote><em>À lire aussi : <a href="{site_url}">Toute l\'actualité sur Actu TV 09</a></em></blockquote>'
        )
    content = insert_block_middle(content, block)

    return content


def insert_block_middle(content: str, block: str) -> str:
    """Insère un bloc HTML au milieu du contenu, après le paragraphe
    le plus proche de la moitié (jamais après le dernier paragraphe
    s'il y en a au moins 3). Sans paragraphe identifiable, le bloc
    est ajouté à la fin."""
    positions = [m.end() for m in re.finditer(r"</p>", content, flags=re.IGNORECASE)]
    if len(positions) < 3:
        return f"{content}\n{block}".strip()
    target = len(content) // 2
    cut = min(positions[:-1], key=lambda pos: abs(pos - target))
    return f"{content[:cut]}\n{block}\n{content[cut:]}".strip()


def build_news_article_schema(
    title: str,
    description: str,
    article_url: str,
    site_url: str,
    section: str,
    keywords: list[str],
    image_url: str = "",
) -> str:
    """Génère un balisage JSON-LD NewsArticle riche pour l'indexation."""
    now_iso = datetime.now(timezone.utc).isoformat()
    schema_obj: dict = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": title,
        "description": description,
        "articleSection": section,
        "keywords": ", ".join(keywords[:5]),
        "inLanguage": "fr-FR",
        "datePublished": now_iso,
        "dateModified": now_iso,
        "mainEntityOfPage": {
            "@type": "WebPage",
            "@id": article_url,
        },
        "publisher": {
            "@type": "NewsMediaOrganization",
            "name": "Actu TV 09",
            "url": site_url,
        },
    }
    if image_url:
        schema_obj["image"] = [image_url]
    return f'<script type="application/ld+json">{json.dumps(schema_obj, ensure_ascii=False)}</script>'


def extract_json_object(raw_content: str) -> dict:
    """Extrait un objet JSON de manière fiable même entouré de fences Markdown."""
    if not raw_content or not isinstance(raw_content, str):
        raise ValueError("Réponse LLM vide ou non textuelle.")

    cleaned = raw_content.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start_idx = cleaned.find("{")
    if start_idx != -1:
        decoder = json.JSONDecoder()
        parsed, _ = decoder.raw_decode(cleaned[start_idx:])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Impossible d'extraire un objet JSON valide depuis la réponse du modèle.")


def call_llm_json(prompt: str) -> str:
    """Appelle OpenRouter en priorité, puis Groq en secours rapide (clés via BrainBot)."""
    openrouter_key = request_key_from_orchestrator("openrouter", OPENROUTER_API_KEY)
    groq_key = request_key_from_orchestrator("groq", GROQ_API_KEY)

    providers = []
    if openrouter_key:
        providers.append({
            "name": "OpenRouter",
            "url": "https://openrouter.ai/api/v1/chat/completions",
            "api_key": openrouter_key,
            "model": "openrouter/free",
        })
    if groq_key:
        # llama-3.1-8b-instant et llama-3.3-70b-versatile ont été retirés
        # du free tier Groq le 16/08/2026 (404 model_not_found constaté le
        # 19/12/2026) : remplacements officiels gpt-oss-20b (rapide) et
        # gpt-oss-120b (qualité).
        for groq_model in ("openai/gpt-oss-20b", "openai/gpt-oss-120b"):
            providers.append({
                "name": f"Groq ({groq_model})",
                "url": "https://api.groq.com/openai/v1/chat/completions",
                "api_key": groq_key,
                "model": groq_model,
                # gpt-oss rejette response_format json_object (400 constaté
                # sur AutoDetails le 17/12/2026, revu ici le 19/12) :
                # l'extraction JSON sait lire le JSON libre.
                "json_mode": False,
            })

    if not providers:
        raise RuntimeError("Aucune clé LLM disponible (BrainBot ni variables d'env).")

    last_error = None
    for provider in providers:
        # Un retry sur erreur transitoire (429/5xx/timeout/réponse vide) :
        # un hoquet d'un fournisseur ne doit pas coûter l'article quand le
        # suivant est lui aussi momentanément indisponible.
        for attempt in (1, 2):
            try:
                headers = {
                    "Authorization": f"Bearer {provider['api_key']}",
                    "Content-Type": "application/json",
                }
                payload = {
                    "model": provider["model"],
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.45,
                }
                if provider.get("json_mode", True):
                    payload["response_format"] = {"type": "json_object"}
                else:
                    # gpt-oss raisonne avant de répondre : sans budget
                    # explicite, le JSON arrive tronqué (constaté 19/12).
                    payload["max_tokens"] = 8192
                    payload["reasoning_effort"] = "low"
                response = requests.post(
                    provider["url"],
                    headers=headers,
                    json=payload,
                    # Les modèles gpt-oss raisonnent avant de répondre :
                    # 35 s était trop court sur les longs prompts.
                    timeout=60,
                )
                if response.status_code >= 400:
                    # Corps d'erreur journalisé (tronqué) : un 400 sans
                    # détail est indiagnosticable depuis les logs Actions.
                    raise RuntimeError(
                        f"HTTP {response.status_code} {provider['name']} : {response.text[:300]}"
                    )
                data = response.json()
                choices = data.get("choices") or []
                if not choices:
                    raise ValueError(f"Réponse {provider['name']} sans choix : {data}")
                content = choices[0].get("message", {}).get("content", "")
                finish = choices[0].get("finish_reason") or ""
                if content:
                    if finish == "length":
                        print(
                            f"    [Avertissement LLM {provider['name']}] Réponse tronquée "
                            f"(finish_reason=length, {len(content)} caractères) : tentative suivante."
                        )
                        raise ValueError(f"Réponse {provider['name']} tronquée (length).")
                    # Succès journalisé avec le fournisseur : sans cette
                    # ligne, les logs ne nomment que les échecs et le
                    # générateur d'un article publié reste indémontrable.
                    print(
                        f"    [LLM] Réponse {provider['name']} reçue "
                        f"({len(content)} caractères)."
                    )
                    return content
                raise ValueError(f"Réponse {provider['name']} vide.")
            except Exception as exc:
                last_error = exc
                print(f"    [Avertissement LLM {provider['name']}] Échec (tentative {attempt}/2) : {exc}")

    raise RuntimeError(f"Tous les fournisseurs LLM ont échoué : {last_error}")


def resolve_candidate_url(raw_link: str) -> str:
    """Tente d'extraire une URL directe si un paramètre de redirection est présent."""
    if not raw_link:
        return ""
    parsed = urlparse(raw_link)
    qs = parse_qs(parsed.query)
    for key in ("url", "u", "q"):
        if key in qs and qs[key]:
            candidate = unquote(qs[key][0])
            if candidate.startswith("http"):
                return candidate
    return raw_link


def _extract_paragraphs_from_html(html_text: str) -> list[str]:
    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript", "form"]):
        tag.decompose()
    container = soup.find("article") or soup.find("main") or soup.body
    if not container:
        return []
    paragraphs = [
        re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
        for p in container.find_all("p")
    ]
    return [p for p in paragraphs if len(p) >= 45]


def fetch_article_context(link: str, fallback_summary: str) -> str:
    """Récupère un extrait de texte de la page source (y compris après redirection Google News)."""
    target_url = resolve_candidate_url(link)
    if not target_url:
        return fallback_summary

    try:
        resp = requests.get(target_url, headers=HEADERS_RSS, timeout=10, allow_redirects=True)
        resp.raise_for_status()

        if "news.google.com" in resp.url:
            soup_gn = BeautifulSoup(resp.text, "html.parser")
            for a_tag in soup_gn.find_all("a", href=True):
                href = a_tag["href"]
                if href.startswith("http") and "google." not in href:
                    resp = requests.get(href, headers=HEADERS_RSS, timeout=10, allow_redirects=True)
                    resp.raise_for_status()
                    break

        if "news.google.com" in resp.url:
            return fallback_summary

        meaningful = _extract_paragraphs_from_html(resp.text)
        if not meaningful:
            return fallback_summary

        extracted = "\n".join(meaningful[:16])[:4500]
        return f"{fallback_summary}\n\nExtrait du contexte source :\n{extracted}".strip()
    except Exception:
        return fallback_summary


# Zone de couverture éditoriale : Ariège + Midi-Pyrénées (8 départements).
# Un sujet explicitement situé hors de cette zone (Biarritz, Blain, Gard…)
# est écarté des passes locales et faits divers ; sans lieu identifiable,
# le sujet reste publiable (fait divers national sans lieu nommé).
_ARIEGE_MARKERS = (
    "ariege", "foix", "pamiers", "saint girons", "lavelanet", "tarascon",
    "mirepoix", "saverdun", "mazeres", "lezat", "varilhes", "ax les thermes",
    "vicdessos", "massat", "seix", "prat bonrepaux", "saint lizier",
    "castillon en couserans", "ustou", "aulus", "luzenac", "tarascon sur ariege",
    "bezac", "mercus", "saint paul de jarrat", "montgailhard", "vernajoul",
    "ferrieres sur ariege", "ganac", "serres sur arget", "brassac",
    "les cabannes", "belesta", "chalabre",
)
_MIDI_MARKERS = (
    "midi pyrenees", "toulouse", "haute garonne", "gers", "tarn",
    "aveyron", "hautes pyrenees", "tarbes", "lourdes", "montauban",
    "tarn et garonne", "albi", "cahors", "rodez", "auch", "millau",
    "villefranche de rouergue", "flagnac", "castres", "colomiers",
    "blagnac", "muret", "figeac", "lannemezan", "bagneres de bigorre",
    "saint gaudens", "revel", "lavaur", "gaillac", "decazeville",
    "pyrenees", "lot", "gourdon", "souillac", "moissac", "castelsarrasin",
)
_HORS_ZONE_MARKERS = (
    "biarritz", "pays basque", "bayonne", "blain", "loire atlantique",
    "bretagne", "normandie", "alpes", "provence", "corse", "vosges",
    "jura", "paris", "lyon", "marseille", "bordeaux", "gironde", "landes",
    "dordogne", "gard", "herault", "aude", "lozere", "montpellier",
    "nimes", "perpignan", "carcassonne", "beziers", "narbonne", "ales",
    "languedoc", "roussillon", "charente", "vienne",
    # Gentilés des villes hors zone : « un Nîmois » (22/12/2026) passait
    # en zone « inconnu » donc publiable en Faits Divers, le marqueur
    # « nimes » ne matchant pas le gentilé.
    "nimois", "nimoise", "gardois", "gardoise", "montpellierain",
    "montpellieraine", "heraultais", "heraultaise", "perpignanais",
    "perpignanaise", "biterrois", "biterroise", "carcassonnais",
    "carcassonnaise", "audois", "audoise", "narbonnais", "narbonnaise",
    "alesien", "alesienne", "lozerien", "lozerienne",
    "cantal", "correze", "cevennes", "aubrac", "massif central",
    "pau", "bearn", "pyrenees atlantiques", "agen", "lot et garonne",
    "lille", "nord", "pas de calais", "amiens", "reims", "strasbourg",
    "nantes", "rennes", "grenoble", "nice", "toulon", "clermont", "dijon",
    "orleans", "tours", "angers", "le mans", "brest", "metz", "nancy",
    "rouen", "caen", "limoges", "poitiers", "besancon", "saint etienne",
    "havre", "dunkerque", "arras", "lens", "valenciennes", "compiegne",
    "haute marne", "colombey", "grand est", "bourgogne", "franche comte",
    "ile de france", "hauts de france", "auvergne", "rhone alpes",
    "nouvelle aquitaine", "pays de la loire", "centre val de loire",
)


def _zone_sur_texte(texte: str) -> str:
    norm = re.sub(r"[^a-z0-9]+", " ", normalize_text(texte)).strip()
    padded = f" {norm} "
    def hit(markers) -> bool:
        return any(f" {m} " in padded or norm.startswith(m + " ") or norm.endswith(" " + m) for m in markers)
    if hit(_ARIEGE_MARKERS):
        return "ariege"
    if hit(("pyrenees atlantiques", "pays basque", "biarritz", "bayonne")):
        return "hors_zone"
    if hit(_MIDI_MARKERS):
        return "midi"
    if hit(_HORS_ZONE_MARKERS):
        return "hors_zone"
    return "inconnu"


def detect_zone(title: str, summary: str) -> str:
    """Zone géographique du sujet : ariege / midi / hors_zone / inconnu.

    Le titre prime : les extraits générés glissent parfois un lieu
    parasite (« Blain … dans le département de l'Ariège », 20/12) qui
    inverserait le verdict. Sans lieu dans le titre, on juge sur
    titre + résumé.
    """
    zone_titre = _zone_sur_texte(title)
    if zone_titre != "inconnu":
        return zone_titre
    return _zone_sur_texte(f"{title} {summary}")



_INTERNATIONAL_MARKERS = (
    "ukraine", "russie", "etats unis", "americain", "chine", "chinois",
    "israel", "gaza", "palestin", "iran", "irak", "syrie", "liban",
    "afrique", "asie", "amerique", "europeen", "union europeenne",
    "otan", "onu", "sommet international", "guerre", "conflit arme",
    "royaume uni", "allemagne", "espagne", "italie", "belgique",
    "suisse", "canada", "japon", "inde", "bresil", "mexique",
    "australie", "turquie", "pologne", "grece", "portugal",
)
_NATIONAL_MAJEUR_MARKERS = (
    "deuil national", "etat d urgence", "attentat en france",
    "catastrophe nationale", "discours du president de la republique",
    "dissolution de l assemblee nationale", "referendum national",
)


def monde_acceptable(title: str, summary: str) -> bool:
    """Monde = international uniquement (27/12/2026, Colombey).

    Un sujet France hors Ariège/Midi-Pyrénées (Haute-Marne...) n'a
    rien à faire en Monde ni en une. Refusé sauf marqueur
    international explicite ou événement national majeur cadré.
    """
    norm = " " + re.sub(r"[^a-z0-9]+", " ", normalize_text(f"{title} {summary}")) + " "
    if any(f" {m} " in norm for m in _NATIONAL_MAJEUR_MARKERS):
        return True
    if detect_zone(title, summary) == "hors_zone":
        return any(f" {m} " in norm for m in _INTERNATIONAL_MARKERS)
    # Sujet sans lieu mais explicitement français et sans angle
    # international : pas du Monde.
    if (" france " in norm or " francais " in norm) and not any(
        f" {m} " in norm for m in _INTERNATIONAL_MARKERS
    ):
        return False
    return True


LOCAL_CATEGORIES = ("Ariège", "Midi pyrénées", "Société")


def detect_local_category(title: str, summary: str) -> str:
    """Catégorie du quota local : jamais Faits divers.

    Le quota local (3/jour) doit se remplir en Midi pyrénées / Société ;
    les faits divers ont leur propre passe, toujours publiée. Sans cette
    séparation, detect_preferred_category classait presque tout en Faits
    divers (1 mot-clé suffit) et les rubriques locales restaient vides
    (17/12/2026 : 12 faits divers sur 13 articles).
    """
    if detect_zone(title, summary) == "ariege":
        return "Ariège"
    norm = normalize_text(f"{title} {summary}")
    if any(k in norm for k in ("societe", "education", "college", "lycee", "ecole", "sante", "hopital", "logement", "emploi", "agriculture", "culture", "festival", "sport")):
        return "Société"
    return "Midi pyrénées"


def detect_preferred_category(title: str, summary: str, is_world: bool = False) -> str:
    """Déduit la catégorie la plus adaptée à partir du contenu."""
    if is_world:
        return "Monde"
    norm = normalize_text(f"{title} {summary}")
    fd_hits = sum(1 for kw in FAITS_DIVERS_KEYWORDS if kw in norm)
    if fd_hits >= 1:
        return "Faits divers"
    if detect_zone(title, summary) == "ariege":
        return "Ariège"
    if "midi pyrenees" in norm or "occitanie" in norm:
        return "Midi pyrénées"
    if any(k in norm for k in ("societe", "education", "college", "lycee", "sante", "hopital", "logement")):
        return "Société"
    return "Midi pyrénées"


def score_entry_importance(
    title: str,
    summary: str,
    is_world: bool = False,
    prefer_midi_pyrenees: bool = False,
    prefer_faits_divers: bool = False,
) -> int:
    """Attribue un score d'importance éditoriale selon le créneau et le type de sujet."""
    norm = normalize_text(f"{title} {summary}")
    score = 0

    high_kw = WORLD_HIGH_IMPORTANCE_KEYWORDS if is_world else LOCAL_HIGH_IMPORTANCE_KEYWORDS
    for kw, pts in high_kw.items():
        if kw in norm:
            score += pts

    if prefer_midi_pyrenees and ("midi pyrenees" in norm or "occitanie" in norm or "ariege" in norm):
        score += 4

    if prefer_faits_divers and any(kw in norm for kw in FAITS_DIVERS_KEYWORDS):
        score += 5

    for kw, pts in LOW_IMPORTANCE_KEYWORDS.items():
        if kw in norm:
            score += pts

    if len(summary) > 160:
        score += 1

    if not is_world:
        for kw, pts in LOCAL_UTILITY_KEYWORDS.items():
            if kw in norm:
                score += pts
        # Ancrage géographique explicite : un sujet local sans lieu
        # identifiable ne sert ni le lecteur ni le référencement local.
        zone = detect_zone(title, summary)
        if zone == "ariege":
            score += 6
        elif zone == "midi":
            score += 3
        elif zone == "inconnu":
            score -= 8
        if any(m in norm for m in CLICKBAIT_MARKERS):
            score -= 6

    return score


# Slugs des articles déjà publiés (remplis par get_already_published_titles) :
# un slug déjà pris signifie que WordPress créerait un « -2 », donc un doublon.
PUBLISHED_SLUGS: set[str] = set()


def get_already_published_titles() -> list[str]:
    titles: list[str] = []
    PUBLISHED_SLUGS.clear()
    try:
        for page in (1, 2):
            res = requests.get(
                f"{WP_URL}/wp-json/wp/v2/posts",
                params={"per_page": 100, "page": page, "status": "any"},
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=15,
            )
            if res.status_code == 200:
                batch = res.json()
                if not isinstance(batch, list) or not batch:
                    break
                for post in batch:
                    if isinstance(post, dict):
                        t = normalize_text(
                            BeautifulSoup(post.get("title", {}).get("rendered", ""), "html.parser").get_text()
                        )
                        if t:
                            titles.append(t)
                        slug = str(post.get("slug") or "").strip()
                        if slug:
                            PUBLISHED_SLUGS.add(slug)
                if len(batch) < 100:
                    break
            else:
                if page == 1:
                    print(f"    [Avertissement WP Titres] Statut {res.status_code}")
                break
    except Exception as e:
        print(f"    [Erreur WP Titres] {e}")
    return titles


def get_recent_posts_for_internal_linking() -> list[dict]:
    """Récupère les derniers articles publiés pour le maillage interne."""
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={"per_page": 20, "status": "publish"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code == 200:
            posts = []
            for p in res.json():
                clean_title = BeautifulSoup(
                    p.get("title", {}).get("rendered", ""), "html.parser"
                ).get_text().strip()
                link = p.get("link", "")
                if clean_title and link:
                    posts.append({"title": clean_title, "link": link})
            return posts
    except Exception as e:
        print(f"    [Erreur Maillage Interne] {e}")
    return []


def get_or_create_category(category_name: str) -> int:
    # Comparaison normalisée (casse/accents) : « Faits Divers » doit
    # résoudre vers « Faits divers », pas retomber sur Midi pyrénées
    # (défaut du 21/12 : le bloc Faits divers de l'accueil affichait
    # les articles Midi).
    chosen = next(
        (
            allowed
            for allowed in ALLOWED_CATEGORIES
            if normalize_text(allowed) == normalize_text(category_name)
        ),
        "Midi pyrénées",
    )
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/categories",
            params={"search": chosen, "per_page": 20},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code == 200:
            for cat in res.json():
                if normalize_text(cat.get("name", "")) == normalize_text(chosen):
                    return cat["id"]

        create_res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/categories",
            json={"name": chosen},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if create_res.status_code == 201:
            return create_res.json()["id"]
    except Exception as e:
        print(f"    [Erreur Catégorie] {e}")
    return 1


def get_or_create_tag(tag_name: str) -> int | None:
    cleaned_tag = tag_name.strip()
    if not cleaned_tag:
        return None
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/tags",
            params={"search": cleaned_tag, "per_page": 20},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code == 200:
            for tag in res.json():
                if normalize_text(tag.get("name", "")) == normalize_text(cleaned_tag):
                    return tag["id"]

        create_res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/tags",
            json={"name": cleaned_tag},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if create_res.status_code == 201:
            return create_res.json()["id"]
    except Exception as e:
        print(f"    [Erreur Tag '{cleaned_tag}'] {e}")
    return None


def notify_indexnow(post_url: str) -> tuple[bool, str]:
    """Notifie l'API IndexNow et renvoie (succès, raison).

    La clé vient d'abord de l'environnement (secret GitHub INDEXNOW_KEY), sinon
    de brainbot. Le fichier de clé est vérifié avant l'envoi : sans lui,
    IndexNow rejette la soumission. Chaque échec a une raison explicite qui
    remonte dans le rapport brainbot — jamais de « géré côté plugin » rassurant
    sans preuve (le plugin WordPress peut aussi soumettre, mais le bot ne peut
    pas le vérifier, donc il ne l'affirme pas).
    """
    if not post_url:
        return False, "url_absente"

    indexnow_key = INDEXNOW_KEY or request_key_from_orchestrator("indexnow", "")
    if not indexnow_key:
        print("    [IndexNow] Aucune clé (ni INDEXNOW_KEY ni brainbot) : soumission non tentée.")
        return False, "cle_absente"

    parsed = urlparse(post_url)
    host = parsed.netloc
    if not host:
        return False, "url_invalide"

    key_location = (INDEXNOW_KEY_LOCATION or "").strip() or f"{parsed.scheme or 'https'}://{host}/{indexnow_key}.txt"

    try:
        key_res = requests.get(key_location, headers=HEADERS_WP, timeout=15)
        if key_res.status_code != 200 or indexnow_key not in key_res.text:
            print(
                f"    [IndexNow] Fichier de clé introuvable ou incohérent : {key_location} "
                f"(HTTP {key_res.status_code})"
            )
            return False, "fichier_cle_introuvable"
    except Exception as e:
        print(f"    [IndexNow] Vérification du fichier de clé impossible : {e}")
        return False, "fichier_cle_introuvable"

    payload = {
        "host": host,
        "key": indexnow_key,
        "keyLocation": key_location,
        "urlList": [post_url],
    }

    try:
        res = requests.post(
            "https://api.indexnow.org/indexnow",
            json=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            timeout=15,
        )
        if res.status_code in (200, 202):
            print(f"    [IndexNow OK ({res.status_code})] URL soumise : {post_url}")
            return True, "ok"
        print(f"    [Avertissement IndexNow {res.status_code}] {res.text[:200]}")
        return False, f"http_{res.status_code}"
    except Exception as e:
        print(f"    [Erreur IndexNow] {e}")
        return False, "erreur_reseau"


def rewrite_article_seo(
    title: str,
    summary: str,
    site_url: str,
    recent_posts: list[dict],
    is_world: bool = False,
    forced_category: str | None = None,
) -> dict:
    if recent_posts:
        posts_list_str = "\n".join(
            [f'- Titre : "{p["title"]}" | Lien : {p["link"]}' for p in recent_posts]
        )
        linking_instructions = f"""
    - MAILLAGE INTERNE EN CITATION & ITALIQUE OBLIGATOIRE : Insère obligatoirement dans le contenu HTML un bloc de citation <blockquote> avec le texte et le lien en ITALIQUE (balise <em>) mettant en avant un article connexe parmi cette liste :
    {posts_list_str}
    Format attendu : <blockquote><em>À lire aussi : <a href="URL_DE_L_ARTICLE">Titre exact de l'article</a></em></blockquote>
    """
    else:
        linking_instructions = f"""
    - MAILLAGE INTERNE EN CITATION & ITALIQUE OBLIGATOIRE : Insère, AU MILIEU de l'article (après la deuxième section, jamais en fin d'article), un bloc de citation <blockquote><em>À lire aussi : <a href="{site_url}">Toute l'actualité sur Actu TV 09</a></em></blockquote>.
    """

    if is_world:
        editorial_role = (
            "Tu es journaliste international et rédacteur SEO senior pour la rubrique Monde du média Actu TV 09. "
            "Traite cette actualité étrangère majeure avec clarté, rigueur géopolitique et pédagogie pour un lectorat français, "
            "en rédigeant de vraies phrases complètes, fluides et bien ponctuées. N'invente aucun lien artificiel avec l'Ariège."
        )
        category_instruction = '"nom_categorie": "Monde"'
        keywords_example = '["Mot-clé principal", "Pays ou région concernée", "Actualité internationale", "Enjeu géopolitique"]'
    elif forced_category == "Faits divers":
        editorial_role = (
            "Tu es journaliste faits divers et rédacteur SEO senior pour Actu TV 09 (Ariège et Midi-Pyrénées). "
            "Rédige un compte rendu factuel, sobre, précis et respectueux des personnes concernées, "
            "avec des phrases naturelles et complètes, en précisant le lieu, le déroulement des faits et les suites connues."
        )
        category_instruction = '"nom_categorie": "Faits divers"'
        keywords_example = '["Mot-clé principal", "Faits divers", "Ariège", "Commune ou lieu", "Intervention"]'
    else:
        editorial_role = (
            "Tu es journaliste SEO senior et rédacteur d'actualité locale en Ariège (09) et dans le bassin Midi-Pyrénées pour Actu TV 09. "
            "Rédige des phrases naturelles, fluides et grammaticalement complètes (jamais de suite de mots-clés sans verbe), "
            "explique clairement les faits, le contexte territorial précis en Ariège et en Midi-Pyrénées "
            "et les conséquences concrètes pour les habitants et acteurs locaux."
        )
        category_instruction = '"nom_categorie": "Choisis obligatoirement parmi : Ariège, Midi pyrénées, Faits divers, Société, Monde, Medias"'
        keywords_example = '["Mot-clé principal", "Midi-Pyrénées", "Ariège", "Commune ou lieu", "Sujet précis"]'

    prompt = f"""
    {editorial_role}
    À partir des informations suivantes :
    Titre source : {title}
    Éléments d'information : {summary}

    Rédige un article journalistique original, clair, utile, factuel et optimisé pour le référencement naturel (SEO et plugin SureRank).

    Règles éditoriales et SEO strictes :
    - TITRE SEO <= 58 CARACTÈRES : "titre_seo" doit faire entre 42 et 58 caractères (espaces compris, strictement sous 60 caractères). Écris un vrai titre de presse lisible et naturel avec un verbe ou une formulation claire, le sujet et le lieu/pays concerné. Le titre doit être une phrase complète et autonome : il ne doit jamais se terminer par un mot de liaison (de, du, des, en, pour, à, le, la, et…) ni donner l'impression d'être coupé. Compte les caractères ; en cas de doute, écris un titre plus court plutôt qu'un titre amputé. INTERDICTION d'accoler des mots-clés bruts type "neige skieurs" ou "manifestation crise logement". Pas de point final, pas de guillemets.
    - SLUG SEO : "slug_url" court (3 à 5 mots séparés par des tirets), clair, en minuscules sans accents, reflétant le titre SEO.
    - MÉTA-DESCRIPTION : "meta_description" entre 135 et 155 caractères, rédigée en une ou deux phrases naturelles qui résument l'enjeu de l'article avec un repère géographique pertinent, sans suite de mots-clés collés.
    - INTERDICTION ABSOLUE : Ne cite jamais le nom d'un autre média ou journal concurrent (pas de mention de France 24, Le Monde, La Dépêche, AFP, Reuters, etc.). Une citation autorisée ci-dessous est attribuée à la personne qui parle, jamais au média source.
    - ORIGINALITÉ STRICTE (ANTI-PLAGIAT) : les éléments d'information ci-dessus sont une matière première factuelle, pas un texte à réécrire phrase par phrase. Procède en deux temps : d'abord extrais les faits (qui, quoi, où, quand, chiffres, suites connues), ensuite rédige un article nouveau, avec ta propre structure et ton propre angle : ordre des informations différent de celui de la source, phrases entièrement nouvelles, vocabulaire et tournures personnels. INTERDICTION de reprendre une suite de plus de 6 mots consécutifs du titre source ou du texte source, même en changeant un ou deux mots, même en inversant deux propositions, même en gardant la phrase et en remplaçant des synonymes. Les noms propres, lieux, dates et chiffres peuvent être repris isolément, jamais dans la phrase qui les entourait dans la source. Ne reprends ni le titre source (ton titre SEO doit être formulé différemment), ni le chapô source, ni l'ordre de ses paragraphes. Seule exception : une citation courte, 12 mots maximum, entre guillemets « », attribuée nommément à la personne qui l'a prononcée (exemple : « ... », a déclaré le maire de Foix) ; si la source ne nomme pas qui parle, aucune citation. Un contrôle automatique compare ton article à la source avant publication : toute suite recopiée trop longue ou part recopiée trop élevée bloque la publication.
    - FIABILITÉ FACTUELLE : Appuie-toi uniquement sur les faits présents dans le contexte fourni. N'invente aucune déclaration, chiffre, bilan, date ou statistique absents du texte source ; si un détail n'est pas précisé, explique le contexte général sans inventer de chiffres.
    - STRUCTURE HTML PROPRE :
      1. Un chapô <p><strong>...</strong></p> intégrant le mot-clé principal dès les premiers mots et répondant clairement aux faits essentiels (Qui, Quoi, Où, Quand, Pourquoi).
      2. Une synthèse <h2>L'essentiel à retenir</h2> suivie d'une liste <ul> de 3 à 4 points clés complets et informatifs.
      3. Au moins trois sous-titres <h2> rédigés comme de vrais titres de section (jamais de simples mots-clés), suivis de paragraphes <p> aérés et complets (sans attributs style inline).
    - MOTS-CLÉS SEO : Fournis 4 à 5 expressions courtes et naturelles ("mots_cles_seo"), le premier étant le mot-clé principal (2 à 4 mots ciblés).
    - PHOTO : Fournis 3 requêtes photo en anglais ("mots_cles_photo") décrivant des scènes concrètes et photographiables liées au sujet (objets, lieux, actions, animaux). INTERDIT : nom de personne, nom de commune, portrait de personne identifiable, concepts abstraits ("justice", "solidarité"). Exemple pour un secours en montagne : ["mountain rescue helicopter", "firefighters rope rescue", "pyrenees mountain village"].
    - LONGUEUR : Rédige un article développé et substantiel de 600 à 750 mots utiles (minimum {MIN_ARTICLE_WORDS} mots, rejet automatique en dessous). Répartition imposée : chapô de 50 à 70 mots, « L'essentiel à retenir » en 4 points développés, puis au moins 4 sections <h2> de 110 à 150 mots chacune (contexte, déroulement, réactions ou suites, conséquences pratiques), sans inventer aucun fait absent des informations fournies.
    - ANTI-REMPLISSAGE : INTERDICTION de commenter l'absence d'information (« les éléments fournis ne précisent pas… », « aucune autre information n'est disponible… », « il n'est pas possible de savoir… »). Si un fait manque, n'écris rien dessus : développe uniquement le contexte général vérifiable (territoire, institutions, suites habituelles) sans phrases méta sur les sources.

    {linking_instructions}

    - Réponds UNIQUEMENT sous forme d'un objet JSON strict valide contenant exactement ces clés :
      "titre_seo": "Titre SEO naturel de 42 à 58 caractères maximum",
      "slug_url": "url-courte-optimisee",
      "meta_description": "Méta-description naturelle de 135 à 155 caractères",
      "mots_cles_seo": {keywords_example},
      "contenu_html": "Corps complet de l'article en HTML propre",
      "mots_cles_photo": ["requête photo anglaise concrète 1", "requête photo anglaise concrète 2", "requête photo anglaise concrète 3"],
      {category_instruction}
    """

    # Génération + contrôle de longueur, avec une relance d'expansion
    # unique si le premier texte est trop court : le 20/12/2026, les
    # générations de secours (Groq gpt-oss-20b) sont sorties à 239–342
    # mots et rejetées sans seconde chance (7 rejets dans la journée),
    # alors que la seule génération ≥420 mots (511 mots, gpt-oss-120b)
    # a publié. Une relance ciblée coûte un appel LLM de plus, seulement
    # quand le premier texte est rejeté. (Restauré le 21/12/2026 : la
    # PR #22, branchée avant la PR #21, avait silencieusement écrasé
    # cette relance et le journal du fournisseur.)
    word_count = 0
    relance_longueur = False
    longueur_relancee = False
    relance_plagiat = False
    consigne_plagiat = ""
    similarite = None
    # Au plus 3 générations : l'initiale, une relance d'expansion si trop
    # courte, une relance de réécriture si le contrôle anti-plagiat
    # bloque. Chaque relance est unique ; au-delà, rejet fail-closed.
    for _tentative in range(3):
        active_prompt = prompt + consigne_plagiat
        if relance_longueur:
            print(
                f"    [Longueur] Article trop court ({word_count} mots < {MIN_ARTICLE_WORDS}) : "
                "relance d'expansion unique."
            )
            active_prompt += (
                f"\n\nIMPORTANT LONGUEUR : ta première version faisait {word_count} mots, "
                f"sous le minimum de {MIN_ARTICLE_WORDS} mots, et a été rejetée. Réécris "
                "l'article complet en visant 600 à 750 mots : chapô de 50 à 70 mots, "
                "« L'essentiel à retenir » en 4 points développés, puis au moins 4 sections "
                "<h2> de 110 à 150 mots chacune, en développant le contexte, le déroulement "
                "et les conséquences sans inventer aucun fait absent des informations fournies "
                "et sans commenter l'absence d'information."
            )
            relance_longueur = False
        content_str = call_llm_json(active_prompt)
        try:
            article = extract_json_object(content_str)
        except ValueError:
            print(
                f"    [Avertissement LLM] JSON illisible ({len(content_str)} caractères) : "
                f"{content_str[:120]!r}"
            )
            raise

        if not article.get("titre_seo") or not article.get("contenu_html"):
            raise ValueError("Champs obligatoires manquants ('titre_seo' ou 'contenu_html').")

        seo_title = format_seo_title(str(article["titre_seo"]), TARGET_TITLE_MAX)
        if not seo_title:
            seo_title = format_seo_title(title, TARGET_TITLE_MAX)

        if is_world:
            cat_name = "Monde"
        elif forced_category in ALLOWED_CATEGORIES:
            cat_name = forced_category
        else:
            cat_name = str(article.get("nom_categorie") or "Midi pyrénées").strip()
            if cat_name not in ALLOWED_CATEGORIES:
                cat_name = "Midi pyrénées"

        tags = sanitize_tags(article.get("mots_cles_seo"), is_world=is_world)
        focus_keyword = tags[0]

        slug_source = str(article.get("slug_url") or seo_title or focus_keyword)
        slug_url = (
            re.sub(r"[^a-z0-9-]+", "-", normalize_text(slug_source)).strip("-")[:55]
            or ("actu-monde" if is_world else "actu-ariege")
        )

        meta_desc = format_meta_description(
            str(article.get("meta_description") or ""),
            focus_keyword or seo_title,
            MAX_META_LEN,
        )

        body_html = ensure_seo_structure_and_keyword(
            str(article["contenu_html"]),
            focus_keyword,
            meta_desc,
            site_url,
            recent_posts,
        )
        word_count = count_html_words(body_html)
        if word_count < MIN_ARTICLE_WORDS:
            if longueur_relancee or _tentative == 2:
                break
            longueur_relancee = True
            relance_longueur = True
            continue
        # Contrôle anti-plagiat avant image et publication : titre,
        # méta et corps comparés au texte source fourni au modèle.
        similarite = evaluer_similarite_source(
            f"{seo_title}\n{meta_desc}\n{body_html}", f"{title}\n{summary}"
        )
        print(f"    [Anti-plagiat] {_resume_similarite(similarite)}.")
        if not similarite["bloque"]:
            break
        if relance_plagiat or _tentative == 2:
            break
        relance_plagiat = True
        consigne_plagiat = _consigne_relance_plagiat(similarite)
        print("    [Anti-plagiat] Relance de réécriture unique.")
    if word_count < MIN_ARTICLE_WORDS:
        raise ValueError(
            f"Article généré trop court ({word_count} mots < {MIN_ARTICLE_WORDS}) "
            "après relance d'expansion."
        )
    if similarite is not None and similarite["bloque"]:
        raise ValueError(_message_rejet_plagiat(similarite))

    # Garde-fou qualité : un article qui atteint le seuil de mots en
    # commentant l'absence d'information est du remplissage, pas une
    # actualité. Rejeté ici, avant image et publication ; le candidat
    # suivant prend la place (publish_first_valid).
    if intro_tronquee(body_html):
        raise ValueError("Article rejeté : introduction tronquée en pleine phrase.")
    remplissage = compter_phrases_remplissage(body_html)
    if remplissage >= SEUIL_REMPLISSAGE:
        raise ValueError(
            f"Article rejeté pour remplissage : {remplissage} phrases méta "
            f"(seuil {SEUIL_REMPLISSAGE}), source trop pauvre en faits."
        )

    provisional_url = f"{site_url}/{slug_url}/"
    schema_script = build_news_article_schema(
        seo_title,
        meta_desc,
        provisional_url,
        site_url,
        cat_name,
        tags,
    )

    article["titre_seo"] = seo_title
    article["slug_url"] = slug_url
    article["meta_description"] = meta_desc
    article["contenu_html"] = f"{body_html}\n{schema_script}"
    photo_queries = _clean_photo_queries(article.get("mots_cles_photo"))
    if not photo_queries:
        legacy = str(article.get("mot_cle_photo") or "").strip()
        photo_queries = [legacy] if legacy else []
    if not photo_queries:
        photo_queries = _english_queries_for(f"{title} {summary}", is_world=is_world)
    if not photo_queries:
        photo_queries = ["world news diplomacy"] if is_world else ["french village street", "pyrenees village"]
    article["mots_cles_photo"] = photo_queries
    article["mot_cle_photo"] = photo_queries[0]
    article["nom_categorie"] = cat_name
    article["mots_cles_seo"] = tags
    article["focus_keyword"] = focus_keyword

    return article



# --- Anti-doublon visuel (18/12/2026) -------------------------------------
# Constat : la même photo d'accident illustrait 3 articles distincts
# (Auch, Nîmes, Ariège). Le scoring choisissait la meilleure photo du
# mot-clé sans mémoire des photos déjà utilisées. On mémorise l'id
# Unsplash dans la description du média WordPress et on exclut les ids
# déjà en médiathèque ; un rattrapage remplace les doublons existants
# (signature fichiers identique ou même id Unsplash).

_USED_UNSPLASH_IDS: set[str] | None = None


def _unsplash_id_from_media(media: dict) -> str:
    desc = ""
    raw = media.get("description") or {}
    if isinstance(raw, dict):
        desc = str(raw.get("rendered") or "")
    m = re.search(r"unsplash_id:([A-Za-z0-9_-]+)", desc)
    return m.group(1) if m else ""


def _media_signature(media: dict) -> tuple:
    details = media.get("media_details") or {}
    return (details.get("filesize"), details.get("width"), details.get("height"))


def _recent_media(limit: int = 100) -> list[dict]:
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/media",
            params={"per_page": limit, "_fields": "id,description,caption,alt_text,media_details,source_url"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if res.status_code == 200:
            data = res.json()
            return data if isinstance(data, list) else []
    except Exception as e:
        print(f"    [Images] Lecture médiathèque impossible : {e}")
    return []


def _used_unsplash_ids() -> set[str]:
    global _USED_UNSPLASH_IDS
    if _USED_UNSPLASH_IDS is None:
        _USED_UNSPLASH_IDS = {
            uid for uid in (_unsplash_id_from_media(m) for m in _recent_media()) if uid
        }
    return _USED_UNSPLASH_IDS


def _pick_unused_photo(
    results: list[dict],
    keyword: str,
    context: str,
    used_ids: set[str],
    min_score: int = 6,
    local: bool = True,
) -> dict | None:
    """Meilleure photo inutilisée atteignant le seuil de pertinence.

    Avant : aucun seuil — un score de 0 (aucun mot de la requête dans la
    photo) était accepté, d'où les images hors sujet. Les portraits de
    stock sont exclus sauf si la requête les demande explicitement."""
    scored = sorted(
        results,
        key=lambda p: _score_unsplash_photo(p, keyword, context, local=local),
        reverse=True,
    )
    wants_portrait = "portrait" in normalize_text(keyword)
    for photo in scored:
        if str(photo.get("id") or "") in used_ids:
            continue
        if not wants_portrait and _is_portrait_photo(photo):
            continue
        if _score_unsplash_photo(photo, keyword, context, local=local) < min_score:
            continue
        if _photo_offtopic(photo, [keyword], context, local=local):
            continue
        return photo
    return None


def backfill_duplicate_images(max_replace: int = 3) -> int:
    """Remplace les images à la une dupliquées des articles récents.

    Doublon = même signature fichier (taille + dimensions) ou même id
    Unsplash sur plusieurs articles. Le premier article (le plus récent)
    garde son image ; les suivants sont ré-illustrés avec leur mot-clé.
    """
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={"per_page": 30, "_fields": "id,title,featured_media,slug"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if res.status_code != 200:
            return 0
        posts = res.json()
    except Exception as e:
        print(f"    [Images] Rattrapage doublons impossible : {e}")
        return 0
    media_by_id = {m.get("id"): m for m in _recent_media()}
    seen_signatures: dict[tuple, int] = {}
    seen_ids: dict[str, int] = {}
    replaced = 0
    for post in posts:
        if replaced >= max_replace:
            break
        media_id = post.get("featured_media")
        media = media_by_id.get(media_id)
        if not media_id or not media:
            continue
        sig = _media_signature(media)
        uid = _unsplash_id_from_media(media)
        duplicate = (sig[0] and sig in seen_signatures) or (uid and uid in seen_ids)
        if sig[0]:
            seen_signatures.setdefault(sig, post["id"])
        if uid:
            seen_ids.setdefault(uid, post["id"])
        if not duplicate:
            continue
        title = str((post.get("title") or {}).get("rendered") or "")
        alt = str(media.get("alt_text") or title)
        # Ré-illustrer avec des requêtes anglaises déduites du sujet
        # (l'alt est en français, l'index Unsplash est en anglais). La
        # requête stockée n'est pas réutilisée : elle peut être la cause
        # du hors-sujet (voir backfill_offtopic_images).
        queries = _english_queries_for(f"{title} {alt}")
        new_id, _ = upload_unsplash_image(queries or alt, alt, allow_fallback=False)
        if new_id:
            try:
                upd = requests.post(
                    f"{WP_URL}/wp-json/wp/v2/posts/{post['id']}",
                    json={"featured_media": new_id},
                    auth=WP_AUTH,
                    headers=HEADERS_WP,
                    timeout=20,
                )
                if upd.status_code == 200:
                    replaced += 1
                    print(f"    [Images] Doublon remplacé sur l'article {post['id']} ({title[:50]})")
            except Exception as e:
                print(f"    [Images] Remplacement doublon article {post['id']} : {e}")
    return replaced


def _fetch_unsplash_photo(photo_id: str, unsplash_key: str) -> dict | None:
    try:
        res = requests.get(
            f"https://api.unsplash.com/photos/{photo_id}",
            params={"client_id": unsplash_key},
            timeout=15,
        )
        _note_unsplash_quota(res.headers)
        if res.status_code == 200:
            data = res.json()
            return data if isinstance(data, dict) else None
    except Exception as e:
        print(f"    [Images] Lecture photo Unsplash {photo_id} impossible : {e}")
    return None


# Jetons génériques qui ne prouvent rien sur le sujet : une photo de
# vallée pyrénéenne porte « france » dans ses tags et passait le
# détecteur pour un article de procès (article 3797, 19/12/2026).
_GENERIC_PHOTO_TOKENS = {
    "france", "french", "pyrenees", "landscape", "europe", "village",
    "city", "street", "nature", "outdoor", "travel", "people", "person",
    "building", "house", "home", "architecture", "sky", "cloud", "tree",
    "green", "beautiful", "view", "scenic", "background", "wallpaper",
    "old", "historic", "history", "monument", "castle", "church",
}


# Marqueurs géographiques étrangers : une photo d'agriculture en Inde
# a illustré un article aveyronnais le 20/12/2026 (« woman farmer
# working field » → scène d'Asie du Sud). Pour un article local, une
# photo dont les métadonnées situent la scène hors d'Europe est hors
# sujet, même si le thème colle.
_FOREIGN_PHOTO_MARKERS = {
    "india", "indian", "asia", "asian", "bangladesh", "nepal", "pakistan",
    "sri lanka", "china", "chinese", "vietnam", "thailand", "thai",
    "indonesia", "philippines", "japan", "japanese", "korea", "africa",
    "african", "safari", "savanna", "desert", "tropical", "rice paddy",
    "paddy field", "sari", "middle east", "arab", "egypt", "morocco",
    "tunisia", "algeria", "brazil", "mexico", "peru", "bolivia",
    "australia", "outback", "usa", "america", "american", "canada",
    "new york", "los angeles", "texas", "california",
    # Véhicules/signalétique britanniques : une voiture de police UK a
    # illustré un fait divers occitan le 20/12/2026.
    "england", "scotland", "wales", "london", "british", "united kingdom",
    "germany", "berlin", "italy", "rome", "netherlands", "amsterdam",
}

_LOCAL_OK_COUNTRIES = {"france", "spain", "espagne", "andorra", "andorre"}

_EUROPEAN_COUNTRIES = {
    "france", "spain", "espagne", "andorra", "andorre", "italy", "italie",
    "germany", "allemagne", "belgium", "belgique", "switzerland", "suisse",
    "portugal", "netherlands", "pays-bas", "luxembourg", "austria",
    "autriche", "united kingdom", "ireland", "irlande", "poland", "pologne",
    "greece", "grece", "croatia", "croatie", "slovenia", "slovenie",
    "czechia", "tchequie", "hungary", "hongrie", "romania", "roumanie",
    "bulgaria", "bulgarie", "denmark", "danemark", "sweden", "suede",
    "norway", "norvege", "finland", "finlande", "iceland", "islande",
    "estonia", "estonie", "latvia", "lettonie", "lithuania", "lituanie",
    "slovakia", "slovaquie", "malta", "malte", "cyprus", "chypre",
    "montenegro", "serbia", "serbie", "bosnia", "albania", "albanie",
    "north macedonia", "macedoine", "moldova", "moldavie", "ukraine",
    "belarus", "bielorussie", "europe",
}


def _photo_foreign(photo: dict) -> bool:
    """Scène située hors d'Europe d'après les métadonnées Unsplash
    (texte alt/tags ou champ location quand il est renseigné)."""
    text = _photo_text(photo)
    if any(marker in text for marker in _FOREIGN_PHOTO_MARKERS):
        return True
    location = photo.get("location") if isinstance(photo.get("location"), dict) else {}
    country = normalize_text(str(location.get("country") or ""))
    # Paysage pyrénéen espagnol/andorran acceptable ; tout autre pays
    # connu (véhicules, signalétique, architecture différents) est
    # étranger pour un article local français.
    if country and country not in _LOCAL_OK_COUNTRIES:
        return True
    return False


def _photo_offtopic(photo: dict, queries: list[str], context: str = "", local: bool = True) -> bool:
    """Photo hors sujet : portrait de stock, scène hors d'Europe pour
    un article local, ou aucun jeton *sujet* des requêtes anglaises
    retrouvé dans ses métadonnées. Les jetons génériques (france,
    pyrenees, landscape…) ne comptent pas : ils valident n'importe
    quel paysage. Sans requête déductible, on ne juge pas."""
    if _is_portrait_photo(photo):
        return True
    if local and _photo_foreign(photo):
        return True
    if not queries:
        return False
    subject_tokens = {
        tok
        for q in queries
        for tok in re.split(r"[^a-z0-9]+", normalize_text(q))
        if len(tok) >= 3 and tok not in _GENERIC_PHOTO_TOKENS
    }
    if subject_tokens:
        text = _photo_text(photo)
        matched = {tok for tok in subject_tokens if tok in text}
        # Strict (27/12/2026) : au moins 2 termes du sujet, ou 1 terme
        # de lieu propre (nom propre du titre) dans les métadonnées.
        place_tokens = {
            normalize_text(w)
            for w in re.findall(r"[A-ZÀ-Þ][a-zà-ÿ]{3,}", context or "")
        }
        if matched & place_tokens:
            return False
        if len(matched) >= 2:
            return False
        # 1 seul terme mais corroboré alt/description ET tags (ex.
        # firefighters/firefighter) : sujet confirmé, pas générique.
        alt_text = normalize_text(
            f"{photo.get('alt_description') or ''} {photo.get('description') or ''}"
        )
        tags_text = normalize_text(
            " ".join(
                str(tg.get("title") or "")
                for tg in (photo.get("tags") or [])
                if isinstance(tg, dict)
            )
        )
        for tok in matched:
            stem = tok[:-1] if tok.endswith("s") and len(tok) > 4 else tok
            if stem in alt_text and stem in tags_text:
                return False
        return True
    return all(_score_unsplash_photo(photo, q, context) == 0 for q in queries)


def backfill_offtopic_images(max_replace: int = 3) -> int:
    """Ré-illustre les articles récents dont l'image est hors sujet.

    Constat du 19/12/2026 : colline pour une corrida, élagueur pour un
    secours pompiers, portraits de stock sur des personnes réelles. Le
    détecteur relit les métadonnées Unsplash de la photo en place (id
    stocké dans la description du média) et la note contre les requêtes
    anglaises du sujet ; score 0 ou portrait → nouvelle illustration
    (3 max par run, budget séparé des quotas de publication)."""
    unsplash_key = request_key_from_orchestrator("unsplash", UNSPLASH_ACCESS_KEY)
    if not unsplash_key:
        return 0
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={"per_page": 30, "_fields": "id,title,featured_media,slug"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if res.status_code != 200:
            return 0
        posts = res.json()
    except Exception as e:
        print(f"    [Images] Rattrapage hors-sujet impossible : {e}")
        return 0
    media_by_id = {m.get("id"): m for m in _recent_media()}
    replaced = 0
    for post in posts:
        if replaced >= max_replace:
            break
        media_id = post.get("featured_media")
        media = media_by_id.get(media_id)
        if not media_id or not media:
            continue
        uid = _unsplash_id_from_media(media)
        if not uid:
            continue
        title = str((post.get("title") or {}).get("rendered") or "")
        alt = str(media.get("alt_text") or title)
        # Juger contre le sujet de l'article, JAMAIS contre la requête
        # stockée : c'est elle qui a produit l'image suspecte, la noter
        # contre elle-même la valide toujours (hélicoptère de secours
        # noté 9 contre « mountain search rescue » le 19/12/2026).
        queries = _english_queries_for(f"{title} {alt}")
        photo = _fetch_unsplash_photo(uid, unsplash_key)
        if photo is None:
            continue
        is_world = "actu-monde" in str(media.get("source_url") or "")
        if not _photo_offtopic(photo, queries, alt, local=not is_world):
            continue
        print(
            f"    [Images] Hors sujet détecté article {post['id']} ({title[:50]}) : "
            f"« {str(photo.get('alt_description') or '')[:60]} » → ré-illustration"
        )
        new_id, _ = upload_unsplash_image(queries or alt, alt, is_world=is_world, allow_fallback=False)
        if not new_id:
            continue
        try:
            upd = requests.post(
                f"{WP_URL}/wp-json/wp/v2/posts/{post['id']}",
                json={"featured_media": new_id},
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=20,
            )
            if upd.status_code == 200:
                replaced += 1
                print(f"    [Images] Image hors sujet remplacée sur l'article {post['id']}")
        except Exception as e:
            print(f"    [Images] Remplacement hors sujet article {post['id']} : {e}")
    return replaced


def _meta_description_defectueuse(description: str) -> bool:
    """Meta description à réécrire : absente, collée au nom du site
    (« ActuTv09<titre> », gabarit global SureRank), tronquée (« … »,
    coupée en plein mot ou sans ponctuation finale) ou trop longue."""
    desc = re.sub(r"\s+", " ", str(description or "")).strip()
    if not desc:
        return True
    if len(desc) > MAX_META_LEN:
        return True
    if desc.endswith("…") or desc.endswith("..."):
        return True
    if desc[-1] not in ".!?":
        return True
    norm = normalize_text(desc)
    if norm.startswith("actutv09") or norm.startswith("actu tv 09"):
        return True
    return False


def _categories_cibles_reclassement(
    zone: str, actuelles: set[str], fait_divers: bool
) -> set[str] | None:
    """Ensemble de catégories cible d'un reclassement, ou None si rien à faire.

    Géographie d'abord (Ariège / Midi pyrénées), Faits Divers en plus
    pour les vrais faits divers de toute la région, Société conservée
    pour les sujets de société. Un article politique rangé en Faits
    Divers (pollution constatée le 21/12) ressort en géographique +
    Société. Monde n'est jamais touché ; sans lieu identifiable, rien.
    """
    if "Monde" in actuelles:
        return None
    if zone == "hors_zone":
        cibles = {"Faits Divers"}
        return cibles if cibles != actuelles else None
    if zone == "ariege":
        geo = "Ariège"
    elif zone == "midi":
        geo = "Midi pyrénées"
    else:
        return None
    cibles = {geo}
    if fait_divers:
        cibles.add("Faits Divers")
    elif "Société" in actuelles or "Faits Divers" in actuelles:
        cibles.add("Société")
    return cibles if cibles != actuelles else None


def backfill_categories(max_fix: int = 10) -> int:
    """Reclasse les articles récents : géographie + rubrique thématique.

    Depuis le 21/12/2026, chaque article local porte sa catégorie
    géographique (Ariège / Midi pyrénées) et, pour les faits divers, la
    rubrique Faits Divers en plus. Les articles publiés avant dorment
    dans une seule catégorie, et Faits Divers contient des sujets
    politiques. À chaque run, on relit les 100 derniers articles et on
    aligne leurs catégories (borné à max_fix par run, relecture de
    confirmation après écriture).
    """
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={"per_page": 100, "_fields": "id,title,excerpt,categories"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if res.status_code != 200:
            return 0
        posts = res.json()
        cat_res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/categories",
            params={"per_page": 50, "_fields": "id,name"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if cat_res.status_code != 200:
            return 0
        noms_par_id = {c["id"]: c["name"] for c in cat_res.json()}
    except Exception as e:
        print(f"    [Catégories] Reclassement impossible : {e}")
        return 0
    fixed = 0
    for post in posts:
        if fixed >= max_fix:
            break
        post_id = post.get("id")
        cats = post.get("categories") or []
        if not post_id or not cats:
            continue
        actuelles = {noms_par_id.get(c) for c in cats} - {None}
        if not actuelles:
            continue
        title = BeautifulSoup(
            str((post.get("title") or {}).get("rendered") or ""), "html.parser"
        ).get_text().strip()
        excerpt = BeautifulSoup(
            str((post.get("excerpt") or {}).get("rendered") or ""), "html.parser"
        ).get_text().strip()
        cibles = _categories_cibles_reclassement(
            detect_zone(title, excerpt), actuelles, est_fait_divers(title, excerpt)
        )
        if not cibles:
            continue
        cible_ids = sorted(get_or_create_category(c) for c in cibles)
        try:
            upd = requests.post(
                f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
                json={"categories": cible_ids},
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=20,
            )
            if upd.status_code != 200:
                print(f"    [Catégories] Échec reclassement article {post_id} (HTTP {upd.status_code}).")
                continue
            check = requests.get(
                f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
                params={"_fields": "categories"},
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=15,
            )
            if check.status_code == 200 and sorted(check.json().get("categories") or []) == cible_ids:
                fixed += 1
                print(f"    [Catégories] Article {post_id} reclassé {sorted(actuelles)} -> {sorted(cibles)} : {title}")
            else:
                print(f"    [Catégories] Reclassement article {post_id} non confirmé à la relecture.")
        except Exception as e:
            print(f"    [Catégories] Erreur reclassement article {post_id} : {e}")
    if fixed:
        print(f"    [Catégories] {fixed} article(s) reclassé(s) ce run.")
    return fixed


def _lien_interne_mort(url: str) -> bool:
    """True seulement si le lien répond 404/410 de façon certaine.

    Toute erreur réseau ou réponse ambiguë renvoie False : on ne
    réécrit jamais un lien sur un doute."""
    try:
        res = requests.head(url, headers=HEADERS_WP, timeout=10, allow_redirects=True)
        if res.status_code in (404, 410):
            return True
        if res.status_code == 405:  # HEAD refusé : confirmer en GET
            res = requests.get(url, headers=HEADERS_WP, timeout=10, allow_redirects=True)
            return res.status_code in (404, 410)
        return False
    except Exception:
        return False


def repair_dead_internal_links(max_fix: int = 10, scan: int = 100) -> int:
    """Remplace les liens internes morts (articles supprimés) des
    articles récents par un lien vers un article vivant.

    Un lien interne vers une 404 dégrade le référencement de
    l'article source et l'expérience lecteur. À chaque run, on
    relit les `scan` derniers articles, on teste chaque lien
    interne (404/410 certain seulement), et on remplace l'URL
    morte par celle de l'article vivant le plus récent de la même
    catégorie (à défaut, le plus récent tout court), texte d'ancre
    inchangé. Borné à max_fix articles réparés par run, relecture
    de confirmation après écriture."""
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={"per_page": scan, "_fields": "id,link,categories,content"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=30,
        )
        if res.status_code != 200:
            return 0
        posts = res.json()
    except Exception as e:
        print(f"    [Liens] Réparation impossible : {e}")
        return 0
    vivants = [p for p in posts if p.get("link")]
    if not vivants:
        return 0
    base = WP_URL.rstrip("/")
    fixed = 0
    for post in posts:
        if fixed >= max_fix:
            break
        post_id = post.get("id")
        content = str((post.get("content") or {}).get("raw") or (post.get("content") or {}).get("rendered") or "")
        if not post_id or base not in content:
            continue
        hrefs = set(re.findall(r'href="(' + re.escape(base) + r'[^"]*)"', content))
        morts = [h for h in hrefs if h.rstrip("/") != base and _lien_interne_mort(h)]
        if not morts:
            continue
        cats = post.get("categories") or []
        remplacement = next(
            (p["link"] for p in vivants if p.get("id") != post_id and set(p.get("categories") or []) & set(cats)),
            next((p["link"] for p in vivants if p.get("id") != post_id), base + "/"),
        )
        nouveau = content
        for mort in morts:
            nouveau = nouveau.replace(f'href="{mort}"', f'href="{remplacement}"')
        if nouveau == content:
            continue
        try:
            upd = requests.post(
                f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
                json={"content": nouveau},
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=30,
            )
            if upd.status_code not in (200, 201):
                print(f"    [Liens] Article {post_id} : écriture refusée ({upd.status_code})")
                continue
            check = requests.get(
                f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
                params={"_fields": "content"},
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=20,
            )
            relu = str(((check.json().get("content") or {}).get("raw") or "")) if check.status_code == 200 else ""
            if any(f'href="{m}"' in relu for m in morts):
                print(f"    [Liens] Article {post_id} : lien mort encore présent après écriture")
                continue
            fixed += 1
            print(f"    [Liens] Article {post_id} : {len(morts)} lien(s) mort(s) remplacé(s) par {remplacement}")
        except Exception as e:
            print(f"    [Liens] Article {post_id} : {e}")
    if fixed:
        print(f"    [Liens] {fixed} article(s) réparé(s) ce run.")
    return fixed


def backfill_metas(max_fix: int = 5) -> int:
    """Réécrit les meta descriptions SureRank défectueuses des articles
    récents (collées au nom du site, tronquées, absentes).

    Les articles publiés avant la route officielle SureRank (PR #11,
    19/12/2026) gardent la description du gabarit global. À chaque run,
    on relit les metas des 30 derniers articles, on détecte les
    descriptions défectueuses et on les réécrit depuis l'extrait de
    l'article (borné, jamais de mot coupé), avec relecture de
    confirmation via write_surerank_meta. Borné à max_fix par run :
    le stock se résorbe en quelques jours."""
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={"per_page": 30, "_fields": "id,title,excerpt,slug"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )
        if res.status_code != 200:
            return 0
        posts = res.json()
    except Exception as e:
        print(f"    [SureRank] Backfill métas impossible : {e}")
        return 0
    fixed = 0
    for post in posts:
        if fixed >= max_fix:
            break
        post_id = post.get("id")
        if not post_id:
            continue
        try:
            check = requests.get(
                _surerank_route(),
                params={"post_id": post_id, "post_type": "post"},
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=15,
            )
            if check.status_code != 200:
                continue
            data = (check.json().get("data") or {}) if isinstance(check.json(), dict) else {}
        except Exception:
            continue
        if not _meta_description_defectueuse(data.get("page_description") or ""):
            continue
        title = BeautifulSoup(
            str((post.get("title") or {}).get("rendered") or ""), "html.parser"
        ).get_text().strip()
        excerpt = str((post.get("excerpt") or {}).get("rendered") or "")
        new_desc = format_meta_description(excerpt, title)
        if _meta_description_defectueuse(new_desc):
            # Ne jamais écrire une méta que le détecteur jugerait encore
            # défectueuse : le backfill doit converger, pas boucler.
            print(f"    [SureRank] Meta de remplacement encore défectueuse, article {post_id} sauté.")
            continue
        seo_title = str(data.get("page_title") or "").strip() or title
        if write_surerank_meta(post_id, seo_title, new_desc):
            fixed += 1
            print(f"    [SureRank] Meta réécrite (backfill) article {post_id} ({title[:50]})")
    return fixed


_UNSPLASH_QUOTA = {"limit": None, "remaining": None}


def _note_unsplash_quota(headers) -> None:
    """Mémorise le quota Unsplash renvoyé par l'API (X-Ratelimit-*)."""
    try:
        limit = headers.get("X-Ratelimit-Limit")
        remaining = headers.get("X-Ratelimit-Remaining")
        if limit is not None:
            _UNSPLASH_QUOTA["limit"] = int(limit)
        if remaining is not None:
            _UNSPLASH_QUOTA["remaining"] = int(remaining)
    except (TypeError, ValueError):
        pass


def unsplash_quota_line() -> str:
    limit = _UNSPLASH_QUOTA["limit"]
    remaining = _UNSPLASH_QUOTA["remaining"]
    if limit is None or remaining is None:
        return "[Images] Quota Unsplash : non lu ce run"
    line = f"[Images] Quota Unsplash : {remaining}/{limit} requêtes restantes cette heure"
    if remaining <= 10:
        line += " — ⚠️ marge faible"
    return line

# --- Pertinence des images v2 (19/12/2026) ---------------------------------
# Constat du 19/12 (articles du 18/12 relus un par un) : une colline verte
# illustrait la corrida de Palavas, un élagueur le secours des pompiers, un
# pré en brume le maire du Barcarès, et des portraits de stock (femme âgée
# souriante, homme barbu) des articles sur des personnes réelles. Causes :
# une seule requête anglaise de 2 mots, aucun seuil de pertinence (un score
# de 0 était accepté), aucun filtre anti-portrait, et le rattrapage des
# doublons recherchait en français. Correctifs : 3 requêtes anglaises
# concrètes, seuil de pertinence, exclusion des portraits, requêtes de
# secours traduites pour le rattrapage.

_FR_EN_PHOTO_QUERIES = [
    (("pompiers", "secours", "sauvetage", "tyrolienne"), "firefighters rescue"),
    (("incendie", "feu", "flammes", "compteur", "cheminee"), "house fire firefighters"),
    (("gendarmerie", "gendarmes"), "french gendarmerie police"),
    (("police", "policiers", "interpellation"), "police france street"),
    (("corrida", "taureau", "arenes"), "bullfighting arena"),
    (("maire", "mairie", "conseil municipal"), "town hall france"),
    (("sanglier",), "wild boar forest"),
    (("ours",), "brown bear pyrenees"),
    (("tracteur", "agriculteurs", "blocage"), "tractor protest farmers"),
    (("accident", "collision", "sortie de route", "ravin"), "car accident road rescue"),
    (("cambriolage", "vol", "braquage"), "shop burglary police"),
    (("tribunal", "proces", "condamne", "justice"), "courthouse law gavel"),
    (("hopital", "hospitalise", "hospitalisee", "blesse", "blesses", "urgences", "arret cardiaque"), "hospital emergency ambulance"),
    (("neige", "verglas"), "snow pyrenees village"),
    (("inondation", "crue"), "flood river france"),
    (("hommage", "deces", "disparition de", "mort de", "funerailles", "enterrement"), "candle memorial flowers"),
    (("disparu", "disparue", "introuvable", "recherches"), "mountain search rescue"),
    (("concert", "musique", "chanteur", "chanteuse"), "concert stage microphone"),
    (("marche", "foire"), "french village market"),
    (("ecole", "eleves", "college", "lycee"), "school children france"),
    (("election", "vote", "scrutin"), "voting ballot france"),
    (("animaux", "refuge", "chien", "chat"), "animal shelter dog"),
    (("collecte", "solidaire", "aide alimentaire", "banque alimentaire"), "food bank volunteers"),
    (("usine", "industriel", "industrie"), "factory industry france"),
    (("arme", "armes"), "police weapon control"),
    (("ukraine",), "ukraine flag europe"),
    (("manifestation", "greve"), "protest demonstration france"),
    (("train", "gare", "sncf"), "train station france"),
    (("ski", "station de ski"), "ski resort pyrenees"),
]


def _english_queries_for(text_fr: str, is_world: bool = False) -> list[str]:
    """Requêtes photo anglaises déduites d'un texte français (titre, résumé).

    Sert quand le LLM ne fournit pas de requêtes et pour ré-illustrer les
    articles existants (le rattrapage recherchait en français sur Unsplash,
    dont l'index est en anglais)."""
    norm = normalize_text(text_fr)
    queries: list[str] = []
    for fr_tokens, en_query in _FR_EN_PHOTO_QUERIES:
        if any(tok in norm for tok in fr_tokens) and en_query not in queries:
            queries.append(en_query)
        if len(queries) >= 3:
            break
    return queries


def _clean_photo_queries(raw) -> list[str]:
    """Nettoie la liste de requêtes photo renvoyée par le LLM (max 3)."""
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    queries: list[str] = []
    for item in raw:
        q = re.sub(r"[^a-zA-Z0-9 ]+", " ", str(item or "")).strip().lower()
        q = re.sub(r"\s+", " ", q)
        if len(q) >= 4 and q not in queries:
            queries.append(q)
        if len(queries) >= 3:
            break
    return queries


_PORTRAIT_MARKERS = (
    "portrait", "headshot", "selfie", "close up of a", "close-up of a",
    "smiling woman", "smiling man", "smiling person", "smiling girl",
    "smiling boy", "woman smiling", "man smiling", "elderly woman",
    "elderly man", "old woman", "old man", "bearded man", "young woman",
    "young man", "woman portrait", "man portrait",
)


def _photo_text(photo: dict) -> str:
    return normalize_text(
        " ".join(
            [
                str(photo.get("alt_description") or ""),
                str(photo.get("description") or ""),
                " ".join(str(t.get("title") or "") for t in (photo.get("tags") or []) if isinstance(t, dict)),
            ]
        )
    )


def _is_portrait_photo(photo: dict) -> bool:
    """Portrait de stock : à exclure des illustrations d'actualité, car il
    laisse croire qu'il montre la personne réelle de l'article."""
    text = _photo_text(photo)
    return any(marker in text for marker in _PORTRAIT_MARKERS)


def _score_unsplash_photo(photo: dict, keyword: str, context_text: str = "", local: bool = True) -> int:
    """Pertinence d'une photo Unsplash pour l'article.

    Avant : per_page=1, premier résultat pris aveuglément — d'où des images
    hors sujet sur ActuTV09 comme sur AutoDetails (même famille de défaut,
    constatée le 18/12/2026). On score maintenant l'alt_description, la
    description et les tags contre le mot-clé et le titre de l'article.
    """
    text = normalize_text(
        " ".join(
            [
                str(photo.get("alt_description") or ""),
                str(photo.get("description") or ""),
                " ".join(str(t.get("title") or "") for t in (photo.get("tags") or []) if isinstance(t, dict)),
            ]
        )
    )
    if not text:
        return 0
    if local and _photo_foreign(photo):
        return 0
    score = 0
    kw_tokens = [t for t in re.split(r"[^a-z0-9]+", normalize_text(keyword)) if len(t) >= 3]
    for tok in kw_tokens:
        if tok in text:
            score += 3
    ctx_tokens = {
        t for t in re.split(r"[^a-z0-9]+", normalize_text(context_text))
        if len(t) >= 5 and t not in _TITLE_STOPWORDS
    }
    for tok in ctx_tokens:
        if tok in text:
            score += 1
    return score


def upload_unsplash_image(keyword, alt_description: str, is_world: bool = False, allow_fallback: bool = True) -> tuple[int | None, str]:
    unsplash_key = request_key_from_orchestrator("unsplash", UNSPLASH_ACCESS_KEY)
    if not unsplash_key:
        return None, ""

    search_url = "https://api.unsplash.com/search/photos"
    fallbacks = (
        ["world globe diplomacy", "international city skyline"]
        if is_world
        else ["pyrenees landscape", "french countryside"]
    )
    queries = _clean_photo_queries(keyword)
    if not queries and isinstance(keyword, str) and keyword.strip():
        queries = [keyword.strip()]
    # (requête, seuil, est_repli) : les requêtes du sujet doivent atteindre
    # le seuil de pertinence ; les replis paysagers sont le dernier recours
    # (seuil 0, mais portraits toujours exclus) et sont signalés dans le log.
    if not is_world:
        # Ancrer géographiquement : « woman farmer field » seul renvoie
        # des scènes d'Asie du Sud ; la variante « france » d'abord.
        queries = [f"{q} france" if "france" not in q else q for q in queries] + queries
    attempts = [(q, 6, False) for q in queries]
    # Repli strict (27/12/2026) : même seuil 6 et même filtre hors-sujet
    # que les requêtes du sujet ; un paysage passe-partout ne passe plus.
    # Sans photo du sujet, pas d'image plutôt qu'une image trompeuse.
    if allow_fallback:
        attempts += [(q, 6, True) for q in fallbacks]

    photo = None
    chosen_query = ""
    for kw, min_score, is_fallback in attempts:
        try:
            res = requests.get(
                search_url,
                params={
                    "query": kw,
                    "per_page": 15,
                    "orientation": "landscape",
                    "client_id": unsplash_key,
                },
                timeout=15,
            )
            _note_unsplash_quota(res.headers)
            res.raise_for_status()
            results = res.json().get("results") or []
            if not results:
                print(f"    [Images] Unsplash '{kw}' : aucun résultat, requête suivante")
                continue
            photo = _pick_unused_photo(
                results, kw, alt_description, _used_unsplash_ids(), min_score=min_score, local=not is_world
            )
            if photo is None:
                print(
                    f"    [Images] Unsplash '{kw}' : aucune photo pertinente et inutilisée "
                    f"(seuil {min_score}), requête suivante"
                )
                continue
            chosen_query = kw
            best_score = _score_unsplash_photo(photo, kw, alt_description, local=not is_world)
            print(
                f"    [Images] Unsplash '{kw}' : {len(results)} résultats, "
                f"choisie (score {best_score}{', repli' if is_fallback else ''}) : "
                f"{str(photo.get('alt_description') or '')[:80]}"
            )
            break
        except Exception as e:
            print(f"    [Avertissement Unsplash '{kw}'] {e}")

    if not photo:
        return None, ""

    img_url = photo.get("urls", {}).get("regular")
    if not img_url:
        return None, ""

    photographer = photo.get("user", {}).get("name", "Unsplash")
    photographer_url = photo.get("user", {}).get("links", {}).get("html", "https://unsplash.com")
    download_location = photo.get("links", {}).get("download_location")

    if download_location:
        try:
            requests.get(
                download_location,
                params={"client_id": unsplash_key},
                timeout=10,
            )
        except Exception as e:
            print(f"    [Avertissement Unsplash download tracking] {e}")

    try:
        img_resp = requests.get(img_url, timeout=20)
        img_resp.raise_for_status()
        img_data = img_resp.content
    except Exception as e:
        print(f"    [Erreur téléchargement image Unsplash] {e}")
        return None, ""

    filename = f"actu-{str(photo.get('id') or 'photo')}.jpg"
    wp_media_headers = {
        **HEADERS_WP,
        "Content-Disposition": f"attachment; filename={filename}",
        "Content-Type": "image/jpeg",
    }
    try:
        media_res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/media",
            headers=wp_media_headers,
            data=img_data,
            auth=WP_AUTH,
            timeout=30,
        )
        if media_res.status_code == 201:
            media_json = media_res.json()
            media_id = media_json["id"]
            source_url = media_json.get("source_url", "")
            caption = (
                f'Photo : <a href="{photographer_url}?utm_source=ariege_actu&utm_medium=referral" '
                f'target="_blank" rel="noopener">{photographer}</a> / Unsplash'
            )
            photo_id = str(photo.get("id") or "")
            description_parts = []
            if photo_id:
                description_parts.append(f"unsplash_id:{photo_id}")
            if chosen_query:
                description_parts.append(f"photo_query:{chosen_query}")
            requests.post(
                f"{WP_URL}/wp-json/wp/v2/media/{media_id}",
                json={
                    "alt_text": alt_description,
                    "caption": caption,
                    "description": " ".join(description_parts),
                },
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=15,
            )
            if photo_id:
                _used_unsplash_ids().add(photo_id)
            return media_id, source_url
        print(f"    [Erreur Upload Média WP {media_res.status_code}] {media_res.text[:200]}")
    except Exception as e:
        print(f"    [Erreur Upload Média WP] {e}")
    return None, ""


_TITLE_STOPWORDS = {
    "dans", "avec", "pour", "chez", "sous", "entre", "apres", "avant",
    "plus", "tres", "aussi", "alors", "ainsi", "depuis", "contre", "vers",
    "sur", "par", "aux", "des", "les", "une", "est", "sont", "qui", "que",
    "ariege", "pyrenees", "midi",
    # Mots génériques des faits divers : deux accidents distincts sur la même
    # autoroute ne doivent pas être confondus (Montpellier vs Vinassan, 17/12).
    "pres", "accident", "autoroute", "circulation", "route", "france",
}


def _title_tokens(text: str) -> set[str]:
    """Jetons significatifs d'un titre : mots de 3+ lettres et codes courts
    avec chiffre (a9, rn20…), hors mots-outils et géographie générique."""
    tokens = set()
    for tok in re.split(r"[^a-z0-9]+", normalize_text(text)):
        if not tok or tok in _TITLE_STOPWORDS:
            continue
        if len(tok) >= 3 or any(ch.isdigit() for ch in tok):
            tokens.add(_CANONICAL_TOKENS.get(tok, tok))
    return tokens


# Variantes morphologiques ramenées à une forme canonique : « neige » et
# « neigeux » désignent le même événement météo mais ne se recouvraient
# pas (triplé neige du 19/12/2026 : articles 3809, 3841, 3849).
_CANONICAL_TOKENS = {
    "neigeux": "neige", "neigeuses": "neige", "enneigement": "neige",
    "neiges": "neige",
    "orageux": "orages", "orage": "orages", "pluvieux": "pluie",
    "pluies": "pluie", "vigilances": "vigilance", "vents": "vent",
    "tempete": "vent", "rafales": "vent", "inondations": "inondation",
    "crues": "crue", "incendies": "incendie", "feux": "incendie",
    "gels": "gel", "brouillards": "brouillard",
}

# Famille météo : un même épisode de vigilance se décline en plusieurs
# titres (« vigilance jaune neige-verglas », « épisode neigeux
# annoncé ») qui ne partagent qu'un jeton météo et le lieu.
_METEO_TOKENS = {
    "vigilance", "neige", "verglas", "vent", "orages", "pluie",
    "inondation", "crue", "canicule", "gel", "brouillard", "secheresse",
}
_LEVEL_TOKENS = {"jaune", "orange", "rouge"}
_PLACE_TOKENS = {
    "ariege", "pyrenees", "bearn", "midi", "toulouse", "foix", "pamiers",
    "alpes", "bretagne", "normandie", "provence", "corse", "vosges",
    "jura", "massif", "central", "cevennes", "aubrac",
    "lavelanet", "tarascon", "saint", "girons", "ax", "thermes", "aude",
    "garonne", "gers", "lot", "tarn", "aveyron", "lozere", "herault",
    "gard", "cantal", "correze", "dordogne", "landais", "landes",
    "gironde", "charente", "vienne", "haute", "hautes",
}
# Zone de couverture du site (Ariège / Midi-Pyrénées / Occitanie) : un
# épisode météo hors de cette zone n'est pas le même événement.
_COVERAGE_PLACE_TOKENS = _PLACE_TOKENS - {
    "alpes", "bretagne", "normandie", "provence", "corse", "vosges",
    "jura", "massif", "central", "cevennes", "aubrac",
}


def _raw_tokens(text: str) -> set[str]:
    return {
        _CANONICAL_TOKENS.get(tok, tok)
        for tok in re.split(r"[^a-z0-9]+", normalize_text(text))
        if tok
    }


def is_already_published(clean_title: str, existing_titles: list[str]) -> bool:
    norm_title = normalize_text(clean_title)
    if not norm_title:
        return False
    if norm_title in existing_titles:
        return True

    significant_words = [
        w for w in norm_title.split() if len(w) >= 5 and w not in {"ariege", "pyrenees", "midi"}
    ]
    if len(significant_words) >= 3:
        for existing in existing_titles:
            if all(w in existing for w in significant_words[:3]):
                return True

    # Similarité par jetons : le titre publié est réécrit par l'IA (SEO), donc
    # différent du titre source. Deux titres qui partagent au moins 3 jetons
    # significatifs et au moins la moitié des jetons du plus court parlent du
    # même événement (ex. « trois morts… choc… contresens » vs « trois
    # personnes tuées… choc frontal » sur l'A9 le 17/12/2026).
    tokens = _title_tokens(clean_title)
    if len(tokens) >= 3:
        # Fréquence des jetons dans les titres déjà publiés : un jeton rare
        # (CBD, un nom propre…) partagé par deux titres du même jour désigne
        # le même événement même si le reste du vocabulaire diffère.
        token_freq: dict[str, int] = {}
        existing_token_sets = []
        for existing in existing_titles:
            existing_tokens = _title_tokens(existing)
            existing_token_sets.append(existing_tokens)
            for tok in existing_tokens:
                token_freq[tok] = token_freq.get(tok, 0) + 1
        for existing_tokens in existing_token_sets:
            if len(existing_tokens) < 3:
                continue
            shared = tokens & existing_tokens
            if len(shared) >= 3 and len(shared) / min(len(tokens), len(existing_tokens)) >= 0.5:
                return True
            # Cas CBD de Foix (17/12/2026) : « relaxe requise pour le
            # producteur de CBD Alain » vs « Producteur CBD Ariège jugé au
            # tribunal » ne partagent que {producteur, cbd} — mais cbd est
            # rare : deux jetons partagés dont un rare suffisent.
            rare_shared = [tok for tok in shared if token_freq.get(tok, 0) <= 2 and len(tok) >= 3]
            if (
                len(shared) >= 2
                and rare_shared
                and len(shared) / min(len(tokens), len(existing_tokens)) >= 0.34
            ):
                return True
    # Famille météo : un même épisode de vigilance produit plusieurs
    # titres qui ne partagent qu'un jeton météo et le lieu ou le niveau
    # d'alerte (triplé du 19/12/2026 : vigilance vent Béarn, vigilance
    # neige-verglas, épisode neigeux Pyrénées). Un jeton météo partagé
    # corroboré par le lieu ou le niveau = même épisode.
    raw_new = _raw_tokens(clean_title)
    meteo_new = raw_new & _METEO_TOKENS
    if meteo_new:
        for existing in existing_titles:
            raw_old = _raw_tokens(existing)
            shared_meteo = meteo_new & raw_old & _METEO_TOKENS
            if not shared_meteo:
                continue
            corroborated = (raw_new & raw_old & _LEVEL_TOKENS) or (
                raw_new & raw_old & _PLACE_TOKENS
            )
            if not corroborated:
                # Phénomène partagé (neige, vent…) sans lieu contradictoire :
                # « épisode neigeux Pyrénées » vs « vigilance neige-verglas
                # quatre départements » (lieu absent du titre publié). Un
                # lieu hors zone de couverture (Alpes, Bretagne…) désigne
                # un autre épisode et ne corrobore pas.
                phenomenon = shared_meteo - {"vigilance"}
                places_new = raw_new & _PLACE_TOKENS
                places_old = raw_old & _PLACE_TOKENS
                foreign_place = places_new - _COVERAGE_PLACE_TOKENS
                conflicting = places_new and places_old and not (places_new & places_old)
                if phenomenon and not foreign_place and not conflicting:
                    corroborated = True
            if corroborated:
                return True
    return False


# Diversité Monde : le 20/12/2026, 13 des 16 derniers articles Monde
# parlaient de la guerre en Ukraine. Un sujet déjà présent dans au
# moins 2 titres récents est pénalisé pour laisser la place aux
# autres actualités mondiales ; une nouvelle majeure (cessez-le-feu,
# sommet…) peut toujours passer grâce à son score d'importance.
_WORLD_TOPICS = {
    "ukraine": ("ukraine", "russie", "russe", "poutine", "zelensky", "otan", "moscou", "kiev", "donbass", "zaporijjia", "flotte fantome", "kremlin"),
    "proche-orient": ("gaza", "israel", "hamas", "liban", "iran", "syrie", "hezbollah", "netanyahu", "palestin"),
    "ameriques": ("trump", "etats-unis", "washington", "amerique", "bresil", "mexique", "canada", "argentine"),
    "asie": ("chine", "japon", "inde", "taiwan", "coree", "pekin", "tokyo", "hong kong"),
    "europe": ("union europeenne", "bruxelles", "allemagne", "espagne", "italie", "royaume-uni", "londres", "berlin", "madrid", "rome", "pologne"),
    "afrique": ("afrique", "mali", "niger", "senegal", "maroc", "algerie", "tunisie", "egypte", "soudan", "congo"),
    "climat-catastrophes": ("climat", "seisme", "ouragan", "inondation", "incendie", "canicule", "tempete", "volcan"),
    "economie": ("inflation", "banque centrale", "petrole", "bourse", "croissance", "recession", "dollar", "euro"),
}


def _world_topic(title: str, summary: str = "") -> str | None:
    norm = normalize_text(f"{title} {summary}")
    for topic, markers in _WORLD_TOPICS.items():
        if any(m in norm for m in markers):
            return topic
    return None


def _world_diversity_penalty(title: str, summary: str, existing_titles: list[str]) -> int:
    """Pénalité si le sujet du candidat domine déjà les titres récents."""
    topic = _world_topic(title, summary)
    if not topic:
        return 0
    recent = sum(1 for t in existing_titles if _world_topic(t) == topic)
    return 6 if recent >= 2 else 0


_LOCAL_TOPICS = {
    "meteo": ("meteo", "neige", "vigilance", "tempete", "inondation", "canicule"),
    "circulation": ("circulation", "route", "rn20", "travaux", "accident"),
    "sante": ("hopital", "sante", "medecin", "urgences"),
    "education": ("ecole", "college", "lycee", "education"),
    "emploi-economie": ("emploi", "entreprise", "usine", "recrutement", "economie"),
    "sport-culture": ("sport", "rugby", "football", "festival", "culture", "concert"),
    "faits-divers": ("gendarmerie", "pompiers", "incendie", "tribunal", "agression"),
}


def _local_topic(title: str, summary: str = "") -> str | None:
    norm = normalize_text(f"{title} {summary}")
    for topic, markers in _LOCAL_TOPICS.items():
        if any(m in norm for m in markers):
            return topic
    return None


def _local_diversity_penalty(title: str, summary: str, existing_titles: list[str]) -> int:
    """Pénalité si le thème local domine déjà les titres récents.

    Même principe que la diversité Monde : à 3 places locales/jour,
    trois articles météo ou trois faits divers d'affilée appauvrissent
    la rubrique et le trafic. Pénalité, pas interdiction : une vraie
    alerte garde un score élevé malgré elle.
    """
    topic = _local_topic(title, summary)
    if not topic:
        return 0
    recent = sum(1 for t in existing_titles if _local_topic(t) == topic)
    return 6 if recent >= 2 else 0


def _best_internal_link(recent_posts: list[dict], context: str) -> dict | None:
    """Article récent le plus proche du sujet, pas simplement le dernier.

    Un lien « À lire aussi » pertinent retient le lecteur et transmet
    un signal thématique ; le dernier article publié, souvent hors
    sujet, ne fait ni l'un ni l'autre.
    """
    if not recent_posts:
        return None
    ctx = set(re.findall(r"[a-z0-9]{4,}", normalize_text(context)))
    if not ctx:
        return recent_posts[0]
    def overlap(post: dict) -> int:
        return len(ctx & set(re.findall(r"[a-z0-9]{4,}", normalize_text(post.get("title", "")))))
    return max(recent_posts, key=overlap)


def collect_ranked_candidates(
    sources: list[str],
    existing_titles: list[str],
    is_world: bool = False,
    limit_per_feed: int = 6,
    prefer_midi_pyrenees: bool = False,
    prefer_faits_divers: bool = False,
    forced_category: str | None = None,
    local_categories_only: bool = False,
) -> list[dict]:
    """Collecte les entrées RSS, filtre les doublons et les sujets faibles, et trie par importance."""
    seen_norm_titles = set(existing_titles)
    candidates = []

    for rss_url in sources:
        print(f"Lecture du flux ({'Monde' if is_world else 'Local'}) : {rss_url}")
        try:
            resp = requests.get(rss_url, headers=HEADERS_RSS, timeout=15)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
        except Exception as e:
            print(f"Erreur lecture flux : {e}")
            continue

        print(f" -> {len(feed.entries)} articles trouvés")

        for entry in feed.entries[:limit_per_feed]:
            clean_title = clean_source_title(entry.get("title", ""))
            norm_title = normalize_text(clean_title)
            if not clean_title or norm_title in seen_norm_titles:
                continue

            if is_already_published(clean_title, existing_titles):
                print(f"    [Ignoré - déjà publié] {clean_title}")
                continue

            summary_raw = entry.get("summary", entry.get("description", clean_title))
            clean_summary = BeautifulSoup(summary_raw, "html.parser").get_text().strip() or clean_title
            importance_score = score_entry_importance(
                clean_title,
                clean_summary,
                is_world=is_world,
                prefer_midi_pyrenees=prefer_midi_pyrenees,
                prefer_faits_divers=prefer_faits_divers,
            )

            if importance_score < 0:
                print(f"    [Ignoré - sujet faible (score {importance_score})] {clean_title}")
                continue

            if is_world and not monde_acceptable(clean_title, clean_summary):
                print(f"    [Ignoré - Monde: sujet France hors zone] {clean_title}")
                continue

            if is_world:
                penalty = _world_diversity_penalty(clean_title, clean_summary, existing_titles)
                if penalty:
                    importance_score -= penalty
                    print(f"    [Monde - diversité] Sujet déjà dominant, score -{penalty} : {clean_title}")

            if not is_world:
                penalty = _local_diversity_penalty(clean_title, clean_summary, existing_titles)
                if penalty:
                    importance_score -= penalty
                    print(f"    [Local - diversité] Thème déjà dominant, score -{penalty} : {clean_title}")

            if not is_world and detect_zone(clean_title, clean_summary) == "hors_zone":
                print(f"    [Ignoré - hors zone de couverture] {clean_title}")
                continue

            if forced_category == "Faits divers" and not est_fait_divers(clean_title, clean_summary):
                print(f"    [Ignoré - pas un fait divers] {clean_title}")
                continue

            seen_norm_titles.add(norm_title)
            candidates.append({
                "title": clean_title,
                "summary": clean_summary,
                "link": entry.get("link", ""),
                "score": importance_score,
                "is_world": is_world,
                "forced_category": forced_category or (
                    detect_local_category(clean_title, clean_summary)
                    if local_categories_only
                    else detect_preferred_category(clean_title, clean_summary, is_world=is_world)
                ),
            })

    candidates.sort(key=lambda item: item["score"], reverse=True)
    return candidates


def categories_for_article(
    cat_name: str, is_world: bool, title: str, summary: str
) -> list[str]:
    """Catégories d'un article : la géographie d'abord, le thème ensuite.

    Demande du 21/12/2026 : un sujet ariégeois va dans Ariège, un sujet
    hors Ariège dans Midi pyrénées, et les faits divers de toute la
    région restent visibles dans la rubrique Faits Divers. Un fait
    divers de Foix porte donc [Ariège, Faits Divers], un fait divers de
    Toulouse [Midi pyrénées, Faits Divers]. Société reste en rubrique
    secondaire des sujets de société non faits divers.
    """
    if is_world:
        return ["Monde"]
    zone = detect_zone(title, summary)
    geo = "Ariège" if zone == "ariege" else "Midi pyrénées"
    cats = [geo]
    if cat_name == "Faits divers" and est_fait_divers(title, summary):
        cats.append("Faits Divers")
    elif cat_name == "Société":
        cats.append("Société")
    return cats


_FD_MARKERS = (
    "accident", "incendie", "agress", "cambriol", "interpell", "gendarm",
    "pompier", "noyade", "disparition", "proces", "tribunal", "condamn",
    "blesse", "decede", "collision", "carambolage", "explosion",
    "inondation", "tempete", "foudre", "chute mortelle", "agression",
    "vol a", "braquage", "rixe", "violence", "drogue", "trafic",
    "saisie", "perquisition", "garde a vue", "mis en examen",
    "course poursuite", "delit de fuite", "alcool au volant", "fusillade",
    "tue", "tues", "meurtre", "homicide", "couteau", "arme", "tir",
)


_FD_EXCLUSIONS = (
    "hommage", "rendez vous festif", "fete", "festival", "formation des elus",
    "recompense", "distinction", "vacances", "circulation nationale",
    "sainte barbe", "ceremonie", "inauguration", "anniversaire",
)
_FD_FORTS = ("accident", "incendie", "agress", "cambriol", "braquage", "fusillade", "meurtre", "homicide", "noyade", "collision", "explosion", "blesse", "decede", "interpelle", "garde a vue")


def est_fait_divers(title: str, summary: str) -> bool:
    """Vrai si fait divers réel, pas fourre-tout (audit 23/12 : ~5/10 faux).

    Un hommage, une fête, une formation ou une récompense n'est pas un
    fait divers, même si pompiers/gendarmes sont cités ; seul un marqueur
    fort (accident, incendie, agression…) fait exception.
    """
    norm = re.sub(r"[^a-z0-9]+", " ", normalize_text(f"{title} {summary}")).strip()
    padded = f" {norm} "
    if any(f" {m}" in padded for m in _FD_EXCLUSIONS) and not any(f" {m}" in padded for m in _FD_FORTS):
        return False
    return any(f" {m}" in padded for m in _FD_MARKERS)


def publish_candidate(
    item: dict,
    existing_titles: list[str],
    recent_posts: list[dict],
) -> tuple[str | None, str | None, bool, str]:
    clean_title = item["title"]
    is_world = bool(item.get("is_world"))
    forced_category = item.get("forced_category")
    enriched_summary = fetch_article_context(item["link"], item["summary"])
    label = "MONDE" if is_world else (forced_category or "LOCAL").upper()

    print(f"    [Rédaction {label} | Score {item['score']}] {clean_title}")
    try:
        article = rewrite_article_seo(
            clean_title,
            enriched_summary,
            WP_URL,
            recent_posts,
            is_world=is_world,
            forced_category=forced_category,
        )
        # Revérification après réécriture : le titre SEO final peut être un
        # doublon alors que le titre source ne l'était pas en apparence
        # (doublons A9 du 17/12/2026). On s'arrête avant catégories, tags,
        # image et publication.
        final_title = enforce_max_chars(article["titre_seo"], MAX_TITLE_LEN, strip_dangling=True)
        if titre_est_anglais(final_title):
            print(f"    [Ignoré - titre anglais/non français] {final_title}")
            return None, None, False, "titre_anglais"
        if is_already_published(final_title, existing_titles) or article.get("slug_url") in PUBLISHED_SLUGS:
            print(f"    [Ignoré - doublon après réécriture] {final_title}")
            return None, None, False, "doublon"
        cat_name = "Monde" if is_world else article["nom_categorie"]
        cat_names = categories_for_article(
            cat_name, is_world, final_title, enriched_summary
        )
        cat_ids = [get_or_create_category(c) for c in cat_names]

        tag_ids = []
        for t_name in article["mots_cles_seo"]:
            if isinstance(t_name, str):
                t_id = get_or_create_tag(t_name)
                if t_id and t_id not in tag_ids:
                    tag_ids.append(t_id)

        focus_keyword = article["focus_keyword"]
        media_alt = f"Illustration : {article['titre_seo']}"
        # Pas d'image générique de repli : mieux vaut aucune image à la
        # une qu'une photo fausse/réutilisée (audit 23/12).
        media_id, media_url = upload_unsplash_image(
            article.get("mots_cles_photo") or article["mot_cle_photo"],
            media_alt,
            is_world=is_world,
            allow_fallback=False,
        )

        assert len(final_title) <= MAX_TITLE_LEN, f"Titre trop long : {len(final_title)}"

        source_link = str(item.get("link") or "").strip()
        date_fr = datetime.now(PARIS_TZ).strftime("%d/%m/%Y")
        footer = f'<p><em>Publié le {date_fr} par Actu TV 09.</em></p>'
        if source_link.startswith("http"):
            footer = f'<p><em>Publié le {date_fr} par Actu TV 09. <a href="{source_link}" rel="noopener" target="_blank">Source de l\'information</a>.</em></p>'
        contenu_final = article["contenu_html"] + footer
        post_data = {
            "title": final_title,
            "slug": article["slug_url"],
            "excerpt": article["meta_description"],
            "content": contenu_final,
            "status": "publish",
            "categories": cat_ids,
            "tags": tag_ids,
            # Champs SEO SureRank dès la création (ignorés sans risque si la
            # meta n'est pas exposée via REST ; write_surerank_meta confirme).
            "meta": {"_surerank_meta": build_surerank_meta(final_title, article["meta_description"])},
        }
        if media_id is not None:
            post_data["featured_media"] = media_id

        # Recheck juste avant publication (doublon « dents » du 21/12/2026 :
        # deux runs qui se chevauchent ont chacun lu les titres avant que
        # l'autre publie). On relit les derniers titres publiés et on
        # abandonne si un quasi-doublon est apparu entre-temps.
        try:
            fresh = requests.get(
                f"{WP_URL}/wp-json/wp/v2/posts",
                params={"per_page": 20, "status": "publish", "_fields": "title"},
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=15,
            )
            slug_res = requests.get(
                f"{WP_URL}/wp-json/wp/v2/posts",
                params={"slug": article.get("slug_url", ""), "status": "any", "_fields": "id,slug"},
                auth=WP_AUTH, headers=HEADERS_WP, timeout=15,
            )
            if slug_res.status_code == 200 and slug_res.json():
                print(f"    [Ignoré - slug déjà pris, éviterait un -2] {article.get('slug_url')}")
                return None, None, False, "doublon"
            if fresh.status_code == 200:
                fresh_titles = [
                    normalize_text(
                        BeautifulSoup(
                            p.get("title", {}).get("rendered", ""), "html.parser"
                        ).get_text()
                    )
                    for p in fresh.json()
                    if isinstance(p, dict)
                ]
                if is_already_published(final_title, fresh_titles):
                    print(f"    [Ignoré - doublon détecté avant publication] {final_title}")
                    return None, None, False, "doublon"
        except Exception as e:
            print(f"    [Recheck doublon impossible : {e}]")

        # Plafond dur revérifié dans WordPress juste avant publication :
        # un run qui se chevauche ou une publication manuelle entre-temps
        # ne doit pas faire dépasser 4/jour (Monde max 1, autres max 3).
        # Compteur illisible = refus (fail-closed).
        day_start_iso, _ = paris_day_bounds_utc()
        counts = count_today_publications(day_start_iso)
        is_monde = any(
            normalize_text(str(c)) == "monde" for c in cat_names
        )
        if not publication_autorisee(counts, is_monde):
            print(
                f"    [Plafond journalier] Publication refusée "
                f"(compteur WP : {counts}, Monde={is_monde}) : {final_title}"
            )
            return None, None, False, "plafond_journalier"

        res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/posts",
            json=post_data,
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )

        if res.status_code == 201:
            created_post = res.json()
            post_id = created_post.get("id")
            post_url = created_post.get("link") or f"{WP_URL}/{article['slug_url']}/"

            updated_html = build_news_article_schema(
                final_title,
                article["meta_description"],
                post_url,
                WP_URL,
                cat_name,
                article["mots_cles_seo"],
                image_url=media_url,
            )
            final_content = re.sub(
                r'<script type="application/ld\+json">.*?</script>',
                updated_html,
                contenu_final,
                flags=re.DOTALL,
            )
            if post_id and final_content != contenu_final:
                requests.post(
                    f"{WP_URL}/wp-json/wp/v2/posts/{post_id}",
                    json={"content": final_content},
                    auth=WP_AUTH,
                    headers=HEADERS_WP,
                    timeout=15,
                )

            existing_titles.append(normalize_text(final_title))
            existing_titles.append(normalize_text(clean_title))
            if article.get("slug_url"):
                PUBLISHED_SLUGS.add(article["slug_url"])
            print(
                f"    [SUCCÈS {label} ({len(final_title)} car. | Mot-clé: '{focus_keyword}')] "
                f"Article publié dans '{cat_name}' : {final_title} -> {post_url}"
            )
            if post_id:
                write_surerank_meta(post_id, final_title, article["meta_description"], focus_keyword)
            indexed_ok, indexnow_status = notify_indexnow(post_url)
            return final_title, cat_name, indexed_ok, indexnow_status

        print(f"    [ERREUR WP {res.status_code}] : {res.text[:300]}")
    except Exception as e:
        print(f"    [ERREUR TRAITEMENT {label}] : {e}")
    return None, None, False, "non_tente"


def publish_first_valid(
    candidates: list[dict],
    existing_titles: list[str],
    recent_posts: list[dict],
) -> tuple[str | None, str | None, bool, str]:
    for item in candidates:
        title, cat_name, indexed_ok, indexnow_status = publish_candidate(item, existing_titles, recent_posts)
        if title:
            return title, cat_name, indexed_ok, indexnow_status
    return None, None, False, "non_tente"


def publish_up_to(
    candidates: list[dict],
    max_count: int,
    existing_titles: list[str],
    recent_posts: list[dict],
) -> list[tuple[str, str, bool, str]]:
    """Publie jusqu'à max_count articles distincts parmi les candidats.

    Les candidats déjà publiés (titre connu) sont écartés par
    collect_ranked_candidates et par existing_titles, mis à jour à chaque
    publication : aucun doublon dans le même run.
    """
    published: list[tuple[str, str, bool, str]] = []
    for item in candidates:
        if len(published) >= max_count:
            break
        if normalize_text(item["title"]) in existing_titles:
            continue
        title, cat_name, indexed_ok, indexnow_status = publish_candidate(
            item, existing_titles, recent_posts
        )
        if title:
            published.append((title, cat_name, indexed_ok, indexnow_status))
    return published


def run() -> None:
    pending_commands = poll_orchestrator_commands()
    command_names = [str(c.get("command", "")).strip() for c in pending_commands if isinstance(c, dict)]
    force_local = any(cmd in {"generate_drafts", "publish_article", "run_now"} for cmd in command_names)

    bot_active = is_bot_active_in_orchestrator()
    if bot_active is False and not force_local:
        print("    [Orchestrateur] Bot marqué 'en veille' dans BrainBot, publication ignorée.")
        report_to_orchestrator(
            "en veille",
            "Bot en veille dans BrainBot (aucune publication effectuée).",
            {"executed_commands": command_names},
        )
        return

    slot = detect_active_slot(force_local=force_local)
    now_paris = datetime.now(PARIS_TZ).strftime("%Y-%m-%d %H:%M")
    if not slot:
        print(f"    [Horaire] Heure Paris actuelle ({now_paris}) hors fenêtres de publication (7h-22h), rien à publier.")
        report_to_orchestrator(
            "ok",
            f"Hors fenêtre de publication (7h-22h Paris) à {now_paris}.",
            {"published_count": 0, "executed_commands": command_names},
        )
        return

    print(f"    [Créneau actif] {slot} (Paris : {now_paris})")

    # Sans API REST, ni quotas ni anti-doublon ne sont vérifiables : on signale
    # la panne à brainbot au lieu de terminer en « succès » sans rien publier.
    api_ok, api_detail = check_wp_api_health()
    if not api_ok:
        print(f"    [Site] API WordPress en échec ({api_detail}) : publication suspendue.")
        report_to_orchestrator(
            "error",
            f"Site WordPress en erreur ({api_detail} sur /wp-json/) : publication suspendue, vérifier le site.",
            {"slot": slot, "published_count": 0, "wp_api": api_detail, "executed_commands": command_names},
        )
        return

    # Plafond dur journalier (jour de Paris) : 4 publications au total,
    # dont Monde max 1 ; local/Faits divers/Société/autres max 3 ensemble.
    # Compteur WordPress illisible (None) = aucune publication.
    day_start_iso, _afternoon_start_iso = paris_day_bounds_utc()
    counts = count_today_publications(day_start_iso)
    if counts is None:
        print("    [Quota] Comptage impossible (API WordPress) : publication suspendue par prudence.")
        report_to_orchestrator(
            "error",
            "Plafond journalier invérifiable (API WordPress) : publication suspendue (fail-closed).",
            {"slot": slot, "published_count": 0, "executed_commands": command_names},
        )
        return
    monde_today = counts["monde"]
    local_today = counts["non_monde"]
    total_today = counts["total"]
    faits_divers_today = counts["faits_divers"]
    print(
        f"    [Plafond journalier] {total_today}/{DAILY_TOTAL_MAX} publié(s) "
        f"(Monde {monde_today}/{MONDE_DAILY_TARGET}, "
        f"autres {local_today}/{NON_MONDE_DAILY_MAX})"
    )

    existing_titles = get_already_published_titles()
    recent_posts = get_recent_posts_for_internal_linking()
    published_items: list[str] = []
    indexnow_success_count = 0
    indexnow_statuses: list[str] = []

    def _record(results: list[tuple[str, str, bool, str]]) -> None:
        nonlocal indexnow_success_count
        for title, cat, ok, ix_status in results:
            published_items.append(f"[{cat}] {title}")
            indexnow_statuses.append(ix_status)
            if ok:
                indexnow_success_count += 1

    # 1. Faits divers d'abord, dans les 3 places non-Monde du plafond dur.
    fd_candidates = collect_ranked_candidates(
        FAITS_DIVERS_RSS_SOURCES,
        existing_titles,
        is_world=False,
        limit_per_feed=8,
        prefer_faits_divers=True,
        forced_category="Faits divers",
    )
    budget = budget_publication_run(datetime.now(PARIS_TZ).hour, total_today)
    print(f"    [Étalement] budget run : {budget}")
    remaining = daily_quota_remaining(monde_today, local_today)
    fd_published = publish_up_to(
        fd_candidates,
        min(FD_MAX_PER_RUN, budget["fd_max"], budget["total_max"], remaining["local_restant"]),
        existing_titles,
        recent_posts,
    )
    _record(fd_published)
    # Les faits divers consomment une place non-Monde du plafond dur.
    faits_divers_today += len(fd_published)
    local_today += len(fd_published)
    total_today += len(fd_published)

    # 2. Remplir le quota local du jour (Ariège en priorité via les sources
    #    locales, puis Midi-Pyrénées).
    remaining = daily_quota_remaining(monde_today, local_today)
    quota_budget = max(0, min(budget["quota_max"], budget["total_max"] - len(fd_published)))
    if remaining["local_restant"] > 0 and quota_budget > 0:
        local_candidates = collect_ranked_candidates(
            LOCAL_RSS_SOURCES,
            existing_titles,
            is_world=False,
            limit_per_feed=8,
            prefer_midi_pyrenees=True,
            prefer_faits_divers=True,
            local_categories_only=True,
        )
        local_published = publish_up_to(
            local_candidates, min(remaining["local_restant"], quota_budget), existing_titles, recent_posts
        )
        _record(local_published)
        local_today += len(local_published)
        total_today += len(local_published)
    elif remaining["local_restant"] > 0:
        print("    [Étalement] Local reporté au prochain créneau (anti-rafale).")
    else:
        print(f"    [Info Local] Places non-Monde du jour déjà remplies ({local_today}/{NON_MONDE_DAILY_MAX}).")

    # 3. L'article Monde du jour.
    remaining = daily_quota_remaining(monde_today, local_today)
    monde_budget = budget["total_max"] - len(published_items)
    if remaining["monde"] and monde_budget > 0 and (monde_today + local_today) < quota_cible_cumulee(datetime.now(PARIS_TZ).hour):
        world_candidates = collect_ranked_candidates(
            WORLD_RSS_SOURCES,
            existing_titles,
            is_world=True,
            limit_per_feed=10,
            forced_category="Monde",
        )
        world_published = publish_up_to(world_candidates, 1, existing_titles, recent_posts)
        _record(world_published)
        monde_today += len(world_published)
        total_today += len(world_published)
    elif remaining["monde"]:
        print("    [Étalement] Monde reporté au prochain créneau (anti-rafale).")
    else:
        print("    [Info Monde] Quota Monde du jour déjà rempli.")

    # Rattrapage anti-doublon visuel : remplace les images répétées des
    # articles récents (3 max par run, sans bloquer la publication).
    try:
        backfill_duplicate_images()
    except Exception as e:
        print(f"    [Images] Rattrapage doublons en échec : {e}")

    # Rattrapage hors-sujet : ré-illustre les images sans rapport avec
    # l'article (portraits de stock, paysages génériques), 3 max par run.
    try:
        backfill_offtopic_images()
    except Exception as e:
        print(f"    [Images] Rattrapage hors-sujet en échec : {e}")

    # Backfill métas : réécrit les descriptions SureRank collées ou
    # tronquées des anciens articles, 5 max par run.
    try:
        backfill_metas()
        backfill_categories()
        repair_dead_internal_links()
        refresh_fd_best_rated()
    except Exception as e:
        print(f"    [SureRank] Backfill métas en échec : {e}")

    print(f"    {unsplash_quota_line()}")

    if published_items:
        summary_msg = (
            f"[{slot}] {len(published_items)} article(s) publié(s) (IndexNow OK: {indexnow_success_count}/{len(published_items)}) : "
            + " | ".join(published_items)
        )
        indexnow_failures = [s for s in indexnow_statuses if s != "ok"]
        if indexnow_failures:
            summary_msg += f" — ⚠️ IndexNow en échec : {', '.join(indexnow_failures)}"
        report_to_orchestrator(
            "ok",
            summary_msg,
            {
                "slot": slot,
                "published_count": len(published_items),
                "indexnow_indexed_count": indexnow_success_count,
                "indexnow_statuses": indexnow_statuses,
                "articles": published_items,
                "quotas": quotas_snapshot(monde_today, local_today, faits_divers_today),
                "executed_commands": command_names,
            },
        )
    else:
        report_to_orchestrator(
            "ok",
            f"[{slot}] Exécution terminée sans nouvel article publié.",
            {
                "slot": slot,
                "published_count": 0,
                "indexnow_indexed_count": 0,
                "quotas": quotas_snapshot(monde_today, local_today, faits_divers_today),
                "executed_commands": command_names,
            },
        )


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        report_to_orchestrator(
            "error",
            f"Erreur critique dans bot-actutv09 : {exc}",
        )
        raise
