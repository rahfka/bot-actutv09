from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
import json
import os
import random
import re
import unicodedata
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup
import feedparser
import requests

WP_URL = os.environ["WP_URL"].rstrip("/")
WP_USER = os.environ["WP_USER"]
WP_APP_PASS = os.environ["WP_APP_PASS"]
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "").strip()
UNSPLASH_ACCESS_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "").strip()
INDEXNOW_KEY = os.environ.get("INDEXNOW_KEY", "").strip()
INDEXNOW_KEY_LOCATION = os.environ.get("INDEXNOW_KEY_LOCATION", "").strip()

# Variables pour relier bot-actutv09 à l'orchestrateur brainbot
BRAINBOT_URL = os.environ.get("BRAINBOT_URL", "").strip().rstrip("/")
BRAINBOT_REPORT_PATH = os.environ.get("BRAINBOT_REPORT_PATH", "/api/report").strip()
BRAINBOT_BOT_KEY = os.environ.get("BRAINBOT_BOT_KEY", "actu").strip()
ORCHESTRATOR_SECRET = os.environ.get("ORCHESTRATOR_SECRET", "").strip()
BOT_NAME = os.environ.get("BOT_NAME", "bot-actutv09").strip()

WP_AUTH = (WP_USER, WP_APP_PASS)
HEADERS_WP = {"User-Agent": "ActuTV09Bot/1.9"}
HEADERS_RSS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}

MAX_TITLE_LEN = 60
MAX_META_LEN = 155
MIN_ARTICLE_WORDS = 360


# --- Garde-fous qualité (tous réglables par variables d'environnement) ---
# MIN_CONTEXT_CHARS          : nb minimal de caractères extraits de la page source (0 = contrôle désactivé)
# MAX_UNSUPPORTED_NUMBERS    : nb max de chiffres de l'article absents de la source (-1 = contrôle désactivé)
# MIN_LOCAL_SCORE            : score d'importance minimal pour un article local
# MIN_WORLD_SCORE            : score d'importance minimal pour un article Monde
# MAX_ATTEMPTS_PER_SECTION   : nb max de candidats essayés par exécution et par rubrique (Monde / Local)
# LLM_PROVIDER_ORDER         : ordre des fournisseurs LLM, ex. "groq,openrouter"
# OPENROUTER_MODEL           : modèle OpenRouter (par défaut "openrouter/free")
# LLM_TEMPERATURE            : température du modèle (par défaut 0.35)
def _env_int(name: str, default: int) -> int:
    try:
        return int((os.environ.get(name, "") or "").strip() or default)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float((os.environ.get(name, "") or "").strip() or default)
    except ValueError:
        return default


MIN_CONTEXT_CHARS = _env_int("MIN_CONTEXT_CHARS", 800)
MAX_UNSUPPORTED_NUMBERS = _env_int("MAX_UNSUPPORTED_NUMBERS", 0)
MIN_LOCAL_SCORE = _env_int("MIN_LOCAL_SCORE", 2)
MIN_WORLD_SCORE = _env_int("MIN_WORLD_SCORE", 0)
MAX_ATTEMPTS_PER_SECTION = _env_int("MAX_ATTEMPTS_PER_SECTION", 12)
LLM_PROVIDER_ORDER = [
    p.strip().lower()
    for p in (os.environ.get("LLM_PROVIDER_ORDER", "groq,openrouter") or "").split(",")
    if p.strip()
]
OPENROUTER_MODEL = (os.environ.get("OPENROUTER_MODEL", "") or "").strip() or "openrouter/free"
LLM_TEMPERATURE = _env_float("LLM_TEMPERATURE", 0.35)

# Similarité (0 à 1) au-delà de laquelle deux titres sont considérés comme le même sujet
TITLE_SIMILARITY_THRESHOLD = 0.7
CONTEXT_MARKER = "Extrait du contexte source :"

# Compteurs des articles écartés pendant l'exécution (envoyés à brainbot dans le rapport)
SKIP_STATS: dict[str, int] = {
    "contexte_insuffisant": 0,
    "chiffres_non_sources": 0,
    "article_trop_court": 0,
    "doublons_similaires": 0,
    "score_trop_faible": 0,
}


class ArticleRejected(ValueError):
    """Article écarté volontairement par un contrôle qualité (ce n'est pas une panne technique)."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


ALLOWED_CATEGORIES = [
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
    "https://news.google.com/rss/search?q=tourisme+ariege+pyrenees+when:24h&hl=fr&gl=FR&ceid=FR:fr",
]

WORLD_RSS_SOURCES = [
    "https://news.google.com/rss/headlines/section/topic/WORLD?hl=fr&gl=FR&ceid=FR:fr",
    "https://www.france24.com/fr/rss",
    "https://www.francetvinfo.fr/monde.rss",
]

LOCAL_HIGH_IMPORTANCE_KEYWORDS = {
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
    "justice": 3,
    "tribunal": 3,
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


def _orchestrator_headers() -> dict[str, str]:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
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


def clean_source_title(raw_title: str) -> str:
    """Supprime le nom du média source après le dernier séparateur."""
    title = BeautifulSoup(raw_title or "", "html.parser").get_text().strip()
    for separator in [" - ", " | ", " – ", " — "]:
        if separator in title:
            title = title.rsplit(separator, 1)[0]
    return title.strip()


def enforce_max_chars(text: str, max_len: int = MAX_TITLE_LEN) -> str:
    """Garantit strictement une longueur <= max_len caractères (espaces inclus)."""
    cleaned = BeautifulSoup(text or "", "html.parser").get_text()
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -–—|:;,.")
    if len(cleaned) <= max_len:
        return cleaned

    cut = cleaned[:max_len].rstrip()
    last_space = cut.rfind(" ")
    if last_space >= int(max_len * 0.6):
        cut = cut[:last_space].rstrip(" -–—|:;,.")
    result = cut[:max_len].strip(" -–—|:;,.")
    return result if len(result) <= max_len else cleaned[:max_len].strip()


def format_seo_title(raw_text: str, max_len: int = MAX_TITLE_LEN) -> str:
    """Nettoie un titre SEO naturel et applique la limite stricte de caractères."""
    cleaned = clean_source_title(raw_text)
    cleaned = cleaned.replace('"', "").replace("«", "").replace("»", "").strip()
    formatted = enforce_max_chars(cleaned, max_len)
    if formatted:
        return formatted[0].upper() + formatted[1:]
    return ""


def format_meta_description(raw_text: str, fallback_title: str, max_len: int = MAX_META_LEN) -> str:
    """Formate une méta-description propre et bornée sans tronquer un mot."""
    cleaned = BeautifulSoup(raw_text or "", "html.parser").get_text()
    cleaned = re.sub(r"\s+", " ", cleaned).replace('"', "").strip()
    if len(cleaned) < 85:
        cleaned = (
            f"{cleaned} Tous les repères et enjeux locaux à suivre sur Actu TV 09."
            if cleaned
            else f"Retrouvez l'essentiel sur {fallback_title} et les dernières informations en direct."
        )
    return enforce_max_chars(cleaned, max_len)


def sanitize_tags(raw_tags: list, is_world: bool = False) -> list[str]:
    """Filtre et normalise les mots-clés / tags SEO (courts, propres, sans doublons)."""
    cleaned_list: list[str] = []
    seen = set()
    candidates = raw_tags if isinstance(raw_tags, list) else []

    for t in candidates:
        if not isinstance(t, str):
            continue
        item = re.sub(r"\s+", " ", BeautifulSoup(t, "html.parser").get_text()).strip(" -–—.,;:")
        if not item or len(item) < 2 or len(item) > 36:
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
            else ["Ariège", "Pyrénées", "Actualité locale"]
        )
    return cleaned_list


def count_html_words(html_content: str) -> int:
    """Compte le nombre de mots utiles dans un contenu HTML."""
    plain = BeautifulSoup(html_content or "", "html.parser").get_text(" ", strip=True)
    words = [w for w in re.split(r"\s+", plain) if len(w) >= 2]
    return len(words)


def extract_numbers(text: str) -> set[str]:
    """Extrait les nombres d'un texte (séparateurs de milliers et virgule décimale normalisés)."""
    cleaned = (text or "").replace("\u00a0", " ").replace("\u202f", " ")
    cleaned = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", cleaned)
    return {
        number.replace(",", ".")
        for number in re.findall(r"\d+(?:[.,]\d+)?", cleaned)
        if len(number) >= 2
    }


def find_unsupported_numbers(article_html: str, source_text: str) -> list[str]:
    """Liste les nombres présents dans l'article (hors bloc 'À lire aussi') mais absents de la source."""
    soup = BeautifulSoup(article_html or "", "html.parser")
    for tag in soup(["blockquote", "script", "style"]):
        tag.decompose()
    article_numbers = extract_numbers(soup.get_text(" ", strip=True))
    current_year = datetime.now(timezone.utc).year
    allowed = {"09", str(current_year), str(current_year - 1)}
    return sorted(article_numbers - extract_numbers(source_text) - allowed)


RELATED_POST_STOPWORDS = {
    "dans", "pour", "avec", "plus", "cette", "sont", "vers", "chez", "entre", "apres",
    "avant", "sous", "leur", "leurs", "comme", "aussi", "tout", "tous", "mais", "dont",
    "quoi", "elle", "elles", "nous", "vous", "ariege",
}


def _significant_words(text: str) -> set[str]:
    """Mots de 4 lettres et plus (sans accents), hors mots vides, pour comparer des sujets."""
    return {w for w in re.findall(r"[a-z0-9]{4,}", normalize_text(text)) if w not in RELATED_POST_STOPWORDS}


def pick_related_post(recent_posts: list[dict], reference_text: str) -> dict | None:
    """Choisit l'article récent le plus proche du sujet (par mots communs), sinon le plus récent."""
    if not recent_posts:
        return None
    ref_words = _significant_words(reference_text)
    best = recent_posts[0]
    best_overlap = 0
    for post in recent_posts:
        overlap = len(ref_words & _significant_words(post.get("title", "")))
        if overlap > best_overlap:
            best, best_overlap = post, overlap
    return best


def ensure_seo_structure_and_keyword(
    html_content: str,
    focus_keyword: str,
    meta_description: str,
    site_url: str,
    recent_posts: list[dict],
    article_title: str = "",
) -> str:
    """Vérifie/renforce la présence du mot-clé principal dans l'intro, les H2 et le maillage interne."""
    content = (html_content or "").strip()
    kw = (focus_keyword or "").strip()
    kw_norm = normalize_text(kw)
    body_norm = normalize_text(BeautifulSoup(content, "html.parser").get_text(" ", strip=True))

    if kw and kw_norm and kw_norm not in body_norm:
        intro_boost = (
            f"<p><strong>{kw} :</strong> {meta_description}</p>"
        )
        content = f"{intro_boost}\n{content}"

    if kw and "<h2" not in content.lower():
        content = f"{content}\n<h2>Ce qu'il faut retenir sur {kw}</h2>\n<p>{meta_description}</p>"

    if not ("<blockquote>" in content.lower() and "<em>" in content.lower()):
        if recent_posts:
            chosen = pick_related_post(recent_posts, f"{article_title} {kw}") or recent_posts[0]
            block = (
                f'<blockquote><em>À lire aussi : <a href="{chosen["link"]}">{chosen["title"]}</a></em></blockquote>'
            )
        else:
            block = (
                f'<blockquote><em>À lire aussi : <a href="{site_url}">Toute l\'actualité sur Actu TV 09</a></em></blockquote>'
            )
        content = f"{content}\n{block}".strip()

    return content


def build_news_article_schema(
    title: str,
    description: str,
    slug: str,
    site_url: str,
    section: str,
    keywords: list[str],
    image_url: str = "",
) -> str:
    """Génère un balisage JSON-LD NewsArticle riche pour l'indexation."""
    now_iso = datetime.now(timezone.utc).isoformat()
    article_url = f"{site_url}/{slug}/"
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
    """Appelle les fournisseurs LLM dans l'ordre LLM_PROVIDER_ORDER (Groq puis OpenRouter par défaut), clés via BrainBot."""
    openrouter_key = request_key_from_orchestrator("openrouter", OPENROUTER_API_KEY)
    groq_key = request_key_from_orchestrator("groq", GROQ_API_KEY)

    available: dict[str, dict] = {}
    if openrouter_key:
        available["openrouter"] = {
            "name": "OpenRouter",
            "url": "https://openrouter.ai/api/v1/chat/completions",
            "api_key": openrouter_key,
            "model": OPENROUTER_MODEL,
        }
    if groq_key:
        available["groq"] = {
            "name": "Groq",
            "url": "https://api.groq.com/openai/v1/chat/completions",
            "api_key": groq_key,
            "model": "llama-3.3-70b-versatile",
        }

    providers = [available[key] for key in LLM_PROVIDER_ORDER if key in available]
    providers += [prov for key, prov in available.items() if key not in LLM_PROVIDER_ORDER]

    if not providers:
        raise RuntimeError("Aucune clé LLM disponible (BrainBot ni variables d'env).")

    last_error = None
    for provider in providers:
        try:
            headers = {
                "Authorization": f"Bearer {provider['api_key']}",
                "Content-Type": "application/json",
            }
            payload = {
                "model": provider["model"],
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": LLM_TEMPERATURE,
            }
            response = requests.post(
                provider["url"],
                headers=headers,
                json=payload,
                timeout=75,
            )
            response.raise_for_status()
            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                raise ValueError(f"Réponse {provider['name']} sans choix : {data}")
            content = choices[0].get("message", {}).get("content", "")
            if content:
                return content
        except Exception as exc:
            last_error = exc
            print(f"    [Avertissement LLM {provider['name']}] Échec : {exc}")

    raise RuntimeError(f"Tous les fournisseurs LLM ont échoué : {last_error}")


def shorten_title_with_llm(title: str, max_len: int = MAX_TITLE_LEN) -> str:
    """Demande au modèle de raccourcir un titre trop long (évite une coupe brutale). Renvoie '' en cas d'échec."""
    prompt = (
        f"Raccourcis ce titre d'article à {max_len - 5} caractères maximum (espaces compris), "
        "sans changer son sens, sans point final ni guillemets, en gardant le mot-clé principal et le lieu.\n"
        f"Titre : {title}\n"
        'Réponds UNIQUEMENT par un objet JSON strict : {"titre_seo": "..."}'
    )
    try:
        data = extract_json_object(call_llm_json(prompt))
        return str(data.get("titre_seo") or "").strip()
    except Exception as exc:
        print(f"    [Avertissement raccourcissement titre] {exc}")
        return ""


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
        resp = requests.get(target_url, headers=HEADERS_RSS, timeout=12, allow_redirects=True)
        resp.raise_for_status()

        if "news.google.com" in resp.url:
            soup_gn = BeautifulSoup(resp.text, "html.parser")
            for a_tag in soup_gn.find_all("a", href=True):
                href = a_tag["href"]
                if href.startswith("http") and "google." not in href:
                    resp = requests.get(href, headers=HEADERS_RSS, timeout=12, allow_redirects=True)
                    resp.raise_for_status()
                    break

        if "news.google.com" in resp.url:
            return fallback_summary

        meaningful = _extract_paragraphs_from_html(resp.text)
        if not meaningful:
            return fallback_summary

        extracted = "\n".join(meaningful[:14])[:4000]
        return f"{fallback_summary}\n\n{CONTEXT_MARKER}\n{extracted}".strip()
    except Exception:
        return fallback_summary


def has_enough_context(enriched_summary: str) -> bool:
    """Vrai si la page source a pu être lue et fournit assez de matière pour rédiger sans inventer."""
    if MIN_CONTEXT_CHARS <= 0:
        return True
    if CONTEXT_MARKER not in (enriched_summary or ""):
        return False
    extracted_part = enriched_summary.split(CONTEXT_MARKER, 1)[1].strip()
    return len(extracted_part) >= MIN_CONTEXT_CHARS


def keyword_in_text(keyword: str, normalized_text: str) -> bool:
    """Teste un mot-clé en début de mot (évite 'train' dans 'entraineur', accepte les pluriels)."""
    return re.search(rf"\b{re.escape(keyword)}", normalized_text) is not None


def score_entry_importance(title: str, summary: str, is_world: bool = False) -> int:
    """Attribue un score d'importance éditoriale pour prioriser les sujets majeurs."""
    norm = normalize_text(f"{title} {summary}")
    score = 0

    high_kw = WORLD_HIGH_IMPORTANCE_KEYWORDS if is_world else LOCAL_HIGH_IMPORTANCE_KEYWORDS
    for kw, pts in high_kw.items():
        if keyword_in_text(kw, norm):
            score += pts

    for kw, pts in LOW_IMPORTANCE_KEYWORDS.items():
        if keyword_in_text(kw, norm):
            score += pts

    if len(summary) > 160:
        score += 1

    return score


def get_already_published_titles() -> list[str]:
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={"per_page": 100, "status": "any"},
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code == 200:
            return [
                normalize_text(
                    BeautifulSoup(post.get("title", {}).get("rendered", ""), "html.parser").get_text()
                )
                for post in res.json()
                if isinstance(post, dict)
            ]
        print(f"    [Avertissement WP Titres] Statut {res.status_code}")
    except Exception as e:
        print(f"    [Erreur WP Titres] {e}")
    return []


def get_recent_posts_for_internal_linking() -> list[dict]:
    """Récupère les derniers articles publiés pour le maillage interne."""
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={"per_page": 5, "status": "publish"},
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
    chosen = category_name if category_name in ALLOWED_CATEGORIES else "Midi pyrénées"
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


def has_published_world_today(world_cat_id: int) -> bool:
    """Vérifie si un article a déjà été publié dans la catégorie Monde depuis 24h."""
    since_iso = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts",
            params={
                "categories": world_cat_id,
                "after": since_iso,
                "per_page": 1,
                "status": "publish",
            },
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=15,
        )
        if res.status_code == 200:
            return len(res.json()) > 0
    except Exception as e:
        print(f"    [Avertissement vérification quota Monde] {e}")
    return False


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


def notify_indexnow(post_url: str) -> bool:
    """Notifie l'API IndexNow dès la publication d'un nouvel article."""
    indexnow_key = request_key_from_orchestrator("indexnow", INDEXNOW_KEY)
    if not indexnow_key:
        print("    [IndexNow ignoré] INDEXNOW_KEY absent (ni env ni BrainBot).")
        return False
    if not post_url:
        print("    [IndexNow ignoré] post_url vide.")
        return False

    parsed = urlparse(post_url)
    host = parsed.netloc
    if not host:
        print(f"    [IndexNow ignoré] Hôte invalide dans post_url : {post_url}")
        return False

    key_location = (INDEXNOW_KEY_LOCATION or "").strip() or f"{parsed.scheme or 'https'}://{host}/{indexnow_key}.txt"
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
            print(f"    [IndexNow OK ({res.status_code})] URL soumise : {post_url} (keyLocation={key_location})")
            return True
        print(
            f"    [Avertissement IndexNow {res.status_code}] keyLocation={key_location} -> {res.text[:250]}"
        )
        return False
    except Exception as e:
        print(f"    [Erreur IndexNow] {e}")
        return False


def rewrite_article_seo(
    title: str,
    summary: str,
    site_url: str,
    recent_posts: list[dict],
    is_world: bool = False,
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
    - MAILLAGE INTERNE EN CITATION & ITALIQUE OBLIGATOIRE : Insère un bloc de citation <blockquote><em>À lire aussi : <a href="{site_url}">Toute l'actualité sur Actu TV 09</a></em></blockquote>.
    """

    if is_world:
        editorial_role = (
            "Tu es journaliste international et rédacteur SEO senior pour la rubrique Monde du média Actu TV 09. "
            "Traite cette actualité étrangère majeure avec clarté, rigueur géopolitique et pédagogie pour un lectorat français, "
            "avec des phrases fluides, naturelles et bien ponctuées (jamais de suite de mots-clés bruts), "
            "sans inventer de lien artificiel avec l'Ariège."
        )
        category_instruction = '"nom_categorie": "Monde"'
        keywords_example = '["Mot-clé principal", "Pays ou région concernée", "Actualité internationale", "Enjeu géopolitique"]'
    else:
        editorial_role = (
            "Tu es journaliste SEO senior et rédacteur d'actualité locale en Ariège (09) pour Actu TV 09. "
            "Rédige des phrases naturelles, fluides et grammaticalement complètes (jamais de suite de mots-clés sans verbe), "
            "et développe le contexte territorial précis en Ariège et dans les Pyrénées ainsi que les enjeux concrets pour les habitants."
        )
        category_instruction = '"nom_categorie": "Choisis obligatoirement parmi : Midi pyrénées, Faits divers, Société, Monde, Medias"'
        keywords_example = '["Mot-clé principal", "Ariège", "Commune ou lieu", "Sujet précis"]'

    prompt = f"""
    {editorial_role}
    À partir des informations suivantes :
    Titre : {title}
    Éléments d'information : {summary}

    Rédige un article journalistique complet, original, clair, factuel et optimisé pour le référencement naturel (SEO).

    Règles strictes d'optimisation SEO :
    - TITRE SEO <= 60 CARACTÈRES : "titre_seo" doit faire entre 42 et 60 caractères (espaces compris), formuler un vrai titre journalistique clair avec le mot-clé principal et le lieu/pays concerné, sans point final ni guillemets.
    - SLUG SEO : "slug_url" court, clair et pertinent contenant le mot-clé principal (ex: "ariege-nouveau-projet-foix").
    - MÉTA-DESCRIPTION : "meta_description" entre 140 et 155 caractères, résumant l'information clé et incluant le mot-clé principal.
    - INTERDICTION ABSOLUE : Ne cite jamais le nom d'un autre média ou journal concurrent (pas de mention de France 24, Le Monde, La Dépêche, AFP, Reuters, etc.).
    - FIABILITÉ FACTUELLE : Appuie-toi strictement sur les faits fournis. N'invente aucune déclaration, chiffre, date ou statistique absents du contexte.
    - STRUCTURE HTML PROPRE :
      1. Un chapô <p><strong>...</strong></p> intégrant le mot-clé principal dès les premiers mots et répondant à Qui, Quoi, Où, Quand, Pourquoi.
      2. Une synthèse <h2>L'essentiel à retenir</h2> suivie d'une liste <ul> de 4 points clés précis.
      3. Au moins trois sous-titres <h2> descriptifs et informatifs (incluant le mot-clé principal ou des variantes naturelles) suivis de paragraphes <p> clairs et aérés (sans attributs style inline).
    - MOTS-CLÉS SEO : Fournis 4 à 5 expressions courtes et précises ("mots_cles_seo"), le premier étant le mot-clé principal exact.
    - LONGUEUR : Rédige un article développé d'environ 550 à 750 mots utiles (minimum {MIN_ARTICLE_WORDS} mots).

    {linking_instructions}

    - Réponds UNIQUEMENT sous forme d'un objet JSON strict valide contenant exactement ces clés :
      "titre_seo": "Titre SEO de 42 à 60 caractères maximum",
      "slug_url": "url-courte-optimisee",
      "meta_description": "Méta-description de 140 à 155 caractères",
      "mots_cles_seo": {keywords_example},
      "contenu_html": "Corps complet de l'article en HTML propre",
      "mot_cle_photo": "2 mots-clés simples en anglais pour Unsplash",
      {category_instruction}
    """

    content_str = call_llm_json(prompt)
    article = extract_json_object(content_str)

    if not article.get("titre_seo") or not article.get("contenu_html"):
        raise ValueError("Champs obligatoires manquants ('titre_seo' ou 'contenu_html').")

    # Contrôle anti-invention : tout nombre de l'article doit figurer dans la source
    if MAX_UNSUPPORTED_NUMBERS >= 0:
        unsupported_numbers = find_unsupported_numbers(str(article["contenu_html"]), f"{title}\n{summary}")
        if len(unsupported_numbers) > MAX_UNSUPPORTED_NUMBERS:
            raise ArticleRejected(
                "chiffres_non_sources",
                f"Chiffres absents de la source : {', '.join(unsupported_numbers[:8])}",
            )

    # Titre trop long : on demande au modèle de le raccourcir avant toute coupe brutale
    raw_seo_title = clean_source_title(str(article["titre_seo"])).replace('"', "").replace("«", "").replace("»", "").strip()
    if len(raw_seo_title) > MAX_TITLE_LEN:
        print(f"    [Titre trop long ({len(raw_seo_title)} car.)] Demande de raccourcissement au modèle.")
        shortened_title = shorten_title_with_llm(raw_seo_title)
        if shortened_title:
            raw_seo_title = shortened_title

    seo_title = format_seo_title(raw_seo_title, MAX_TITLE_LEN)
    if not seo_title:
        seo_title = format_seo_title(title, MAX_TITLE_LEN)

    cat_name = "Monde" if is_world else str(article.get("nom_categorie") or "Midi pyrénées").strip()
    if cat_name not in ALLOWED_CATEGORIES:
        cat_name = "Midi pyrénées"

    tags = sanitize_tags(article.get("mots_cles_seo"), is_world=is_world)
    focus_keyword = tags[0]

    slug_source = str(article.get("slug_url") or focus_keyword or seo_title)
    slug_url = (
        re.sub(r"[^a-z0-9-]+", "-", normalize_text(slug_source)).strip("-")[:65]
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
        article_title=seo_title,
    )
    word_count = count_html_words(body_html)
    if word_count < MIN_ARTICLE_WORDS:
        raise ArticleRejected(
            "article_trop_court",
            f"Article généré trop court ({word_count} mots < {MIN_ARTICLE_WORDS}).",
        )

    schema_script = build_news_article_schema(
        seo_title,
        meta_desc,
        slug_url,
        site_url,
        cat_name,
        tags,
    )

    article["titre_seo"] = seo_title
    article["slug_url"] = slug_url
    article["meta_description"] = meta_desc
    article["contenu_html"] = f"{body_html}\n{schema_script}"
    article["mot_cle_photo"] = str(
        article.get("mot_cle_photo") or ("world news diplomacy" if is_world else "pyrenees landscape")
    ).strip()
    article["nom_categorie"] = cat_name
    article["mots_cles_seo"] = tags
    article["focus_keyword"] = focus_keyword

    return article


def upload_unsplash_image(keyword: str, alt_description: str, is_world: bool = False) -> tuple[int | None, str]:
    unsplash_key = request_key_from_orchestrator("unsplash", UNSPLASH_ACCESS_KEY)
    if not unsplash_key:
        return None, ""

    search_url = "https://api.unsplash.com/search/photos"
    fallbacks = (
        ["world globe diplomacy", "international city skyline"]
        if is_world
        else ["pyrenees landscape", "french countryside"]
    )
    keywords_to_try = [kw for kw in [keyword, *fallbacks] if kw]

    photo = None
    for kw in keywords_to_try:
        try:
            res = requests.get(
                search_url,
                params={
                    "query": kw,
                    "per_page": 5,
                    "orientation": "landscape",
                    "client_id": unsplash_key,
                },
                timeout=15,
            )
            res.raise_for_status()
            results = res.json().get("results") or []
            if results:
                photo = random.choice(results)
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

    filename = "actu-monde.jpg" if is_world else "actu-ariege.jpg"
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
            requests.post(
                f"{WP_URL}/wp-json/wp/v2/media/{media_id}",
                json={"alt_text": alt_description, "caption": caption},
                auth=WP_AUTH,
                headers=HEADERS_WP,
                timeout=15,
            )
            return media_id, source_url
        print(f"    [Erreur Upload Média WP {media_res.status_code}] {media_res.text[:200]}")
    except Exception as e:
        print(f"    [Erreur Upload Média WP] {e}")
    return None, ""


def is_already_published(clean_title: str, existing_titles: list[str]) -> bool:
    norm_title = normalize_text(clean_title)
    if not norm_title:
        return False
    if norm_title in existing_titles:
        return True

    significant_words = [
        w for w in norm_title.split() if len(w) >= 5 and w != "ariege"
    ]
    if len(significant_words) >= 3:
        for existing in existing_titles:
            if all(w in existing for w in significant_words[:3]):
                return True
    return False


def is_similar_to_any(norm_title: str, other_norm_titles: list[str]) -> bool:
    """Vrai si le titre ressemble fortement à l'un des autres (même sujet repris par un autre média)."""
    if not norm_title:
        return False
    for other in other_norm_titles:
        if other and SequenceMatcher(None, norm_title, other).ratio() >= TITLE_SIMILARITY_THRESHOLD:
            return True
    return False


def collect_ranked_candidates(
    sources: list[str],
    existing_titles: list[str],
    is_world: bool = False,
    limit_per_feed: int = 6,
) -> list[dict]:
    """Collecte les entrées RSS, filtre les doublons et les sujets faibles, et trie par importance."""
    seen_norm_titles = set(existing_titles)
    accepted_norm_titles: list[str] = []
    min_score = MIN_WORLD_SCORE if is_world else MIN_LOCAL_SCORE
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

            if is_similar_to_any(norm_title, accepted_norm_titles) or is_similar_to_any(norm_title, existing_titles):
                SKIP_STATS["doublons_similaires"] += 1
                print(f"    [Ignoré - sujet déjà couvert (titre similaire)] {clean_title}")
                continue

            summary_raw = entry.get("summary", entry.get("description", clean_title))
            clean_summary = BeautifulSoup(summary_raw, "html.parser").get_text().strip() or clean_title
            importance_score = score_entry_importance(clean_title, clean_summary, is_world=is_world)

            if importance_score < min_score:
                SKIP_STATS["score_trop_faible"] += 1
                print(f"    [Ignoré - sujet faible (score {importance_score} < {min_score})] {clean_title}")
                continue

            seen_norm_titles.add(norm_title)
            accepted_norm_titles.append(norm_title)
            candidates.append({
                "title": clean_title,
                "summary": clean_summary,
                "link": entry.get("link", ""),
                "score": importance_score,
            })

    candidates.sort(key=lambda item: item["score"], reverse=True)
    return candidates


def publish_candidate(
    item: dict,
    existing_titles: list[str],
    recent_posts: list[dict],
    is_world: bool = False,
) -> tuple[str | None, bool]:
    clean_title = item["title"]
    enriched_summary = fetch_article_context(item["link"], item["summary"])
    label = "MONDE" if is_world else "LOCAL"

    context_ok = has_enough_context(enriched_summary)
    print(
        f"    [Contexte source {label}] {'suffisant' if context_ok else 'insuffisant'} "
        f"({len(enriched_summary)} car. au total)"
    )
    if not context_ok:
        SKIP_STATS["contexte_insuffisant"] += 1
        print(f"    [Ignoré - contexte source insuffisant] {clean_title}")
        return None, False

    print(f"    [Rédaction {label} | Score {item['score']}] {clean_title}")
    try:
        article = rewrite_article_seo(
            clean_title,
            enriched_summary,
            WP_URL,
            recent_posts,
            is_world=is_world,
        )
        cat_name = "Monde" if is_world else article["nom_categorie"]
        cat_id = get_or_create_category(cat_name)

        tag_ids = []
        for t_name in article["mots_cles_seo"]:
            if isinstance(t_name, str):
                t_id = get_or_create_tag(t_name)
                if t_id and t_id not in tag_ids:
                    tag_ids.append(t_id)

        focus_keyword = article["focus_keyword"]
        media_alt = f"{focus_keyword} — {article['titre_seo']}"
        photo_keyword = "pyrenees landscape" if cat_name == "Faits divers" else article["mot_cle_photo"]
        media_id, media_url = upload_unsplash_image(
            photo_keyword,
            media_alt,
            is_world=is_world,
        )

        final_html = article["contenu_html"]
        if media_url:
            schema_rich = build_news_article_schema(
                article["titre_seo"],
                article["meta_description"],
                article["slug_url"],
                WP_URL,
                cat_name,
                article["mots_cles_seo"],
                image_url=media_url,
            )
            final_html = re.sub(
                r'<script type="application/ld\+json">.*?</script>',
                schema_rich,
                final_html,
                flags=re.DOTALL,
            )

        final_title = enforce_max_chars(article["titre_seo"], MAX_TITLE_LEN)
        assert len(final_title) <= MAX_TITLE_LEN, f"Titre trop long : {len(final_title)}"

        post_data = {
            "title": final_title,
            "slug": article["slug_url"],
            "excerpt": article["meta_description"],
            "content": final_html,
            "status": "publish",
            "categories": [cat_id],
            "tags": tag_ids,
            "meta": {
                "_surerank_keyword": focus_keyword,
                "surerank_keyword": focus_keyword,
                "focus_keyword": focus_keyword,
                "_surerank_description": article["meta_description"],
                "surerank_description": article["meta_description"],
            },
        }
        if media_id is not None:
            post_data["featured_media"] = media_id

        res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/posts",
            json=post_data,
            auth=WP_AUTH,
            headers=HEADERS_WP,
            timeout=20,
        )

        if res.status_code == 201:
            created_post = res.json()
            post_url = created_post.get("link") or f"{WP_URL}/{article['slug_url']}/"
            existing_titles.append(normalize_text(final_title))
            print(
                f"    [SUCCÈS {label} ({len(final_title)} car. | Mot-clé: '{focus_keyword}')] "
                f"Article publié dans '{cat_name}' : {final_title} -> {post_url}"
            )
            indexed_ok = notify_indexnow(post_url)
            return final_title, indexed_ok

        print(f"    [ERREUR WP {res.status_code}] : {res.text[:300]}")
    except ArticleRejected as e:
        SKIP_STATS[e.reason] = SKIP_STATS.get(e.reason, 0) + 1
        print(f"    [Ignoré - contrôle qualité {label} : {e.reason}] {clean_title} -> {e}")
    except Exception as e:
        print(f"    [ERREUR TRAITEMENT {label}] : {e}")
    return None, False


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

    existing_titles = get_already_published_titles()
    recent_posts = get_recent_posts_for_internal_linking()
    published_titles: list[str] = []
    indexnow_success_count = 0

    # 1. Publication quotidienne d'un article majeur dans la catégorie "Monde"
    world_cat_id = get_or_create_category("Monde")
    if not has_published_world_today(world_cat_id):
        world_candidates = collect_ranked_candidates(
            WORLD_RSS_SOURCES,
            existing_titles,
            is_world=True,
            limit_per_feed=10,
        )
        world_attempts = 0
        for item in world_candidates:
            if world_attempts >= MAX_ATTEMPTS_PER_SECTION:
                print(f"    [Info Monde] Limite de {MAX_ATTEMPTS_PER_SECTION} candidats essayés atteinte.")
                break
            world_attempts += 1
            created_title, indexed_ok = publish_candidate(item, existing_titles, recent_posts, is_world=True)
            if created_title:
                published_titles.append(f"[Monde] {created_title}")
                if indexed_ok:
                    indexnow_success_count += 1
                break
    else:
        print("    [Info Monde] Un article Monde a déjà été publié au cours des dernières 24h.")

    # 2. Publication des articles locaux (Ariège)
    local_candidates = collect_ranked_candidates(
        LOCAL_RSS_SOURCES,
        existing_titles,
        is_world=False,
        limit_per_feed=6,
    )
    local_created = 0
    max_local_per_run = 3 if force_local else 2
    local_attempts = 0

    for item in local_candidates:
        if local_created >= max_local_per_run:
            break
        if local_attempts >= MAX_ATTEMPTS_PER_SECTION:
            print(f"    [Info Local] Limite de {MAX_ATTEMPTS_PER_SECTION} candidats essayés atteinte.")
            break
        local_attempts += 1
        created_title, indexed_ok = publish_candidate(item, existing_titles, recent_posts, is_world=False)
        if created_title:
            local_created += 1
            published_titles.append(f"[Local] {created_title}")
            if indexed_ok:
                indexnow_success_count += 1

    if published_titles:
        summary_msg = (
            f"{len(published_titles)} article(s) publié(s) (IndexNow OK: {indexnow_success_count}/{len(published_titles)}) : "
            + " | ".join(published_titles)
        )
        report_to_orchestrator(
            "ok",
            summary_msg,
            {
                "published_count": len(published_titles),
                "indexnow_indexed_count": indexnow_success_count,
                "articles": published_titles,
                "executed_commands": command_names,
                "skipped": dict(SKIP_STATS),
            },
        )
    else:
        report_to_orchestrator(
            "ok",
            "Exécution terminée sans nouvel article publié.",
            {
                "published_count": 0,
                "indexnow_indexed_count": 0,
                "executed_commands": command_names,
                "skipped": dict(SKIP_STATS),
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
