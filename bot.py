import json
import os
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

WP_AUTH = (WP_USER, WP_APP_PASS)
HEADERS_WP = {"User-Agent": "ActuTV09Bot/1.3"}
HEADERS_RSS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    )
}

ALLOWED_CATEGORIES = [
    "Midi pyrénées",
    "Faits divers",
    "Société",
    "Monde",
    "Medias",
]

RSS_SOURCES = [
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

HIGH_IMPORTANCE_KEYWORDS = {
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

LOW_IMPORTANCE_KEYWORDS = {
    "horoscope": -5,
    "loto": -5,
    "euromillions": -5,
    "programme tv": -5,
    "necrologie": -3,
    "obseques": -3,
    "chien perdu": -4,
    "chat perdu": -4,
    "vide-grenier": -2,
    "brocante": -2,
    "quiz": -4,
}


def normalize_text(text: str) -> str:
    """Minuscules et suppression des accents pour les comparaisons."""
    decomposed = unicodedata.normalize("NFD", text.lower())
    without_accents = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", without_accents).strip()


def clean_source_title(raw_title: str) -> str:
    """Supprime le nom du média source après le dernier séparateur."""
    title = BeautifulSoup(raw_title or "", "html.parser").get_text().strip()
    for separator in [" - ", " | ", " – ", " — "]:
        if separator in title:
            title = title.rsplit(separator, 1)[0]
    return title.strip()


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
    """Appelle OpenRouter en priorité, puis Groq en secours si nécessaire."""
    providers = []
    if OPENROUTER_API_KEY:
        providers.append({
            "name": "OpenRouter",
            "url": "https://openrouter.ai/api/v1/chat/completions",
            "api_key": OPENROUTER_API_KEY,
            "model": "openai/gpt-4o-mini",
        })
    if GROQ_API_KEY:
        providers.append({
            "name": "Groq",
            "url": "https://api.groq.com/openai/v1/chat/completions",
            "api_key": GROQ_API_KEY,
            "model": "llama-3.3-70b-versatile",
        })

    if not providers:
        raise RuntimeError("Aucune clé LLM configurée (OPENROUTER_API_KEY ou GROQ_API_KEY).")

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
                "temperature": 0.55,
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


def fetch_article_context(link: str, fallback_summary: str) -> str:
    """Récupère un extrait de texte de la page source pour enrichir le contexte factuel."""
    target_url = resolve_candidate_url(link)
    if not target_url or "news.google.com" in target_url:
        return fallback_summary

    try:
        resp = requests.get(target_url, headers=HEADERS_RSS, timeout=12)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript", "form"]):
            tag.decompose()

        container = soup.find("article") or soup.find("main") or soup.body
        if not container:
            return fallback_summary

        paragraphs = [
            re.sub(r"\s+", " ", p.get_text(" ", strip=True)).strip()
            for p in container.find_all("p")
        ]
        meaningful = [p for p in paragraphs if len(p) >= 45]
        if not meaningful:
            return fallback_summary

        extracted = "\n".join(meaningful[:12])[:3500]
        return f"{fallback_summary}\n\nExtrait du contexte source :\n{extracted}".strip()
    except Exception:
        return fallback_summary


def score_entry_importance(title: str, summary: str) -> int:
    """Attribue un score d'importance éditoriale pour prioriser les sujets majeurs."""
    norm = normalize_text(f"{title} {summary}")
    score = 0

    for kw, pts in HIGH_IMPORTANCE_KEYWORDS.items():
        if kw in norm:
            score += pts

    for kw, pts in LOW_IMPORTANCE_KEYWORDS.items():
        if kw in norm:
            score += pts

    # Légère valorisation des contenus descriptifs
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


def rewrite_article_seo(title: str, summary: str, site_url: str, recent_posts: list[dict]) -> dict:
    if recent_posts:
        posts_list_str = "\n".join(
            [f'- Titre : "{p["title"]}" | Lien : {p["link"]}' for p in recent_posts]
        )
        linking_instructions = f"""
    - MAILLAGE INTERNE EN CITATION & ITALIQUE OBLIGATOIRE : Insère obligatoirement dans le contenu HTML un bloc de citation <blockquote> avec le texte et le lien en ITALIQUE (balise <em>) mettant en avant un article connexe parmi cette liste :
    {posts_list_str}
    Exemple exact de format attendu : <blockquote style="font-size: 18px;"><em>À lire aussi : <a href="URL_DE_L_ARTICLE">Titre exact de l'article</a></em></blockquote>
    """
    else:
        linking_instructions = f"""
    - MAILLAGE INTERNE EN CITATION & ITALIQUE OBLIGATOIRE : Insère un bloc de citation <blockquote style="font-size: 18px;"><em>À lire aussi : <a href="{site_url}">Toute l'actualité sur Actu TV 09</a></em></blockquote>.
    """

    prompt = f"""
    Tu es un journaliste d'investigation et d'actualité locale chevronné en Ariège (09) pour le média Actu TV 09.
    À partir des informations suivantes :
    Titre : {title}
    Éléments d'information : {summary}

    Rédige un article d'actualité approfondi, structuré, rigoureux et original, sans aucun plagiat.

    Règles de précision et de profondeur journalistique :
    - INTERDICTION ABSOLUE : Ne cite jamais le nom d'un autre média ou journal concurrent (pas de mention de La Dépêche, Actu.fr, Gazette, etc.).
    - FIABILITÉ FACTUELLE : Appuie-toi strictement sur les faits fournis ci-dessus. N'invente jamais de déclarations attribuées à une personne précise, ni de montants, dates ou statistiques absents des informations fournies. Si certains détails manquent, explique ce qui reste à préciser ou les enjeux connus du dossier.
    - RICHESSE D'INFORMATION : Développe le contexte territorial en Ariège et dans les Pyrénées (communes, vallées, axes de circulation, services publics, économie ou vie locale concernés), les enjeux concrets pour les habitants et les acteurs du territoire, ainsi que les prochaines étapes ou points de vigilance.
    - CHAPÔ (INTRODUCTION) : Commence obligatoirement l'article par un paragraphe de chapô en GRAS et en taille 18px (<p style="font-size: 18px; line-height: 1.6;"><strong>Synthèse claire et structurée de l'actualité et de son importance.</strong></p>).
    - POINTS CLÉS ("L'ESSENTIEL") : Juste après le chapô, insère obligatoirement une liste à puces de 4 points précis résumant les faits majeurs : <ul style="font-size: 18px; line-height: 1.6;"><li>Point 1</li><li>Point 2</li><li>Point 3</li><li>Point 4</li></ul>.
    - STRUCTURE : Utilise au moins TROIS sous-titres <h2> pertinents au fil du texte (par exemple : les faits et le contexte local, les enjeux économiques ou sociaux, et les suites ou perspectives sur le terrain).
    - TAILLE DE TEXTE : Tous les paragraphes du corps de texte doivent obligatoirement utiliser la balise <p style="font-size: 18px; line-height: 1.6;">.
    - APPEL À L'ENGAGEMENT : Termine par un paragraphe invitant les lecteurs d'Ariège à partager leurs observations ou réactions.
    - LONGUEUR : Vise un article dense, complet et bien développé d'environ **700 à 950 mots**.

    {linking_instructions}

    - Réponds UNIQUEMENT sous forme d'un objet JSON strict valide contenant exactement ces clés :
      "titre_seo": "Titre percutant et informatif de 45 à 60 caractères maximum",
      "slug_url": "url-courte",
      "meta_description": "Extrait SEO accrocheur de 145 à 155 caractères maximum résumant l'article pour Google",
      "mots_cles_seo": ["Ariège", "Actualité locale", "Nom de la ville ou du territoire", "Sujet principal", "Enjeu"],
      "contenu_html": "Corps complet et détaillé de l'article en HTML respectant toutes les consignes (chapô, liste ul à 4 points, au moins trois h2, paragraphes 18px, blockquote italique)",
      "mot_cle_photo": "2 mots-clés simples en anglais pour Unsplash",
      "nom_categorie": "Choisis obligatoirement parmi cette liste exacte : Midi pyrénées, Faits divers, Société, Monde, Medias"
    """

    content_str = call_llm_json(prompt)
    article = extract_json_object(content_str)

    if not article.get("titre_seo") or not article.get("contenu_html"):
        raise ValueError("Champs obligatoires manquants ('titre_seo' ou 'contenu_html').")

    article["titre_seo"] = str(article["titre_seo"]).strip()[:70]
    article["slug_url"] = (
        re.sub(r"[^a-z0-9-]+", "-", normalize_text(str(article.get("slug_url") or article["titre_seo"]))).strip("-")[:70]
        or "actu-ariege"
    )
    article["meta_description"] = str(article.get("meta_description") or "").strip()[:160]
    article["mot_cle_photo"] = str(article.get("mot_cle_photo") or "pyrenees landscape").strip()
    article["nom_categorie"] = str(article.get("nom_categorie") or "Midi pyrénées").strip()

    tags = article.get("mots_cles_seo")
    if not isinstance(tags, list) or not tags:
        article["mots_cles_seo"] = ["Ariège", "Actualité locale"]

    return article


def upload_unsplash_image(keyword: str, alt_description: str) -> int | None:
    if not UNSPLASH_ACCESS_KEY:
        return None

    search_url = "https://api.unsplash.com/search/photos"
    keywords_to_try = [kw for kw in [keyword, "pyrenees landscape", "french countryside"] if kw]

    photo = None
    for kw in keywords_to_try:
        try:
            res = requests.get(
                search_url,
                params={
                    "query": kw,
                    "per_page": 1,
                    "orientation": "landscape",
                    "client_id": UNSPLASH_ACCESS_KEY,
                },
                timeout=15,
            )
            res.raise_for_status()
            results = res.json().get("results") or []
            if results:
                photo = results[0]
                break
        except Exception as e:
            print(f"    [Avertissement Unsplash '{kw}'] {e}")

    if not photo:
        return None

    img_url = photo.get("urls", {}).get("regular")
    if not img_url:
        return None

    photographer = photo.get("user", {}).get("name", "Unsplash")
    photographer_url = photo.get("user", {}).get("links", {}).get("html", "https://unsplash.com")
    download_location = photo.get("links", {}).get("download_location")

    if download_location:
        try:
            requests.get(
                download_location,
                params={"client_id": UNSPLASH_ACCESS_KEY},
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
        return None

    wp_media_headers = {
        **HEADERS_WP,
        "Content-Disposition": "attachment; filename=actu-ariege.jpg",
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
            media_id = media_res.json()["id"]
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
            return media_id
        print(f"    [Erreur Upload Média WP {media_res.status_code}] {media_res.text[:200]}")
    except Exception as e:
        print(f"    [Erreur Upload Média WP] {e}")
    return None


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
        existing_corpus = " ".join(existing_titles)
        if all(w in existing_corpus for w in significant_words[:3]):
            return True
    return False


def collect_ranked_candidates(existing_titles: list[str]) -> list[dict]:
    """Collecte les entrées RSS, filtre les doublons et trie par score d'importance."""
    seen_norm_titles = set(existing_titles)
    candidates = []

    for rss_url in RSS_SOURCES:
        print(f"Lecture du flux : {rss_url}")
        try:
            resp = requests.get(rss_url, headers=HEADERS_RSS, timeout=15)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
        except Exception as e:
            print(f"Erreur lecture flux : {e}")
            continue

        print(f" -> {len(feed.entries)} articles trouvés")

        for entry in feed.entries[:6]:
            clean_title = clean_source_title(entry.get("title", ""))
            norm_title = normalize_text(clean_title)
            if not clean_title or norm_title in seen_norm_titles:
                continue

            if is_already_published(clean_title, existing_titles):
                print(f"    [Ignoré - déjà publié] {clean_title}")
                continue

            summary_raw = entry.get("summary", entry.get("description", clean_title))
            clean_summary = BeautifulSoup(summary_raw, "html.parser").get_text().strip() or clean_title
            importance_score = score_entry_importance(clean_title, clean_summary)

            seen_norm_titles.add(norm_title)
            candidates.append({
                "title": clean_title,
                "summary": clean_summary,
                "link": entry.get("link", ""),
                "score": importance_score,
            })

    candidates.sort(key=lambda item: item["score"], reverse=True)
    return candidates


def run() -> None:
    existing_titles = get_already_published_titles()
    recent_posts = get_recent_posts_for_internal_linking()
    candidates = collect_ranked_candidates(existing_titles)

    articles_created = 0
    max_articles_per_run = 2

    for item in candidates:
        if articles_created >= max_articles_per_run:
            break

        clean_title = item["title"]
        enriched_summary = fetch_article_context(item["link"], item["summary"])

        print(f"    [Rédaction Approfondie | Score {item['score']}] {clean_title}")
        try:
            article = rewrite_article_seo(clean_title, enriched_summary, WP_URL, recent_posts)
            cat_id = get_or_create_category(article["nom_categorie"])

            tag_ids = []
            for t_name in article["mots_cles_seo"]:
                if isinstance(t_name, str):
                    t_id = get_or_create_tag(t_name)
                    if t_id and t_id not in tag_ids:
                        tag_ids.append(t_id)

            media_id = upload_unsplash_image(article["mot_cle_photo"], article["titre_seo"])
            focus_keyword = next(
                (t.strip() for t in article["mots_cles_seo"] if isinstance(t, str) and t.strip()),
                "Ariège",
            )

            post_data = {
                "title": article["titre_seo"],
                "slug": article["slug_url"],
                "excerpt": article["meta_description"],
                "content": article["contenu_html"],
                "status": "publish",
                "categories": [cat_id],
                "tags": tag_ids,
                "meta": {
                    "_surerank_keyword": focus_keyword,
                    "surerank_keyword": focus_keyword,
                    "focus_keyword": focus_keyword,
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
                articles_created += 1
                existing_titles.append(normalize_text(article["titre_seo"]))
                print(f"    [SUCCÈS - ARTICLE APPROFONDI] Article publié : {article['titre_seo']}")
            else:
                print(f"    [ERREUR WP {res.status_code}] : {res.text[:300]}")
        except Exception as e:
            print(f"    [ERREUR TRAITEMENT] : {e}")


if __name__ == "__main__":
    run()
