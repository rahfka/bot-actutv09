import os
import re
import json
import time
import calendar
import traceback
from collections import defaultdict

import feedparser
import requests
from bs4 import BeautifulSoup

WP_URL = os.environ["WP_URL"].strip().strip("[]").rstrip("/")
WP_USER = os.environ["WP_USER"].strip()
WP_APP_PASS = os.environ["WP_APP_PASS"].strip()
OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"].strip()
UNSPLASH_ACCESS_KEY = os.environ["UNSPLASH_ACCESS_KEY"].strip()

MAX_ARTICLES_PER_CATEGORY = 1
ENTRIES_PER_FEED = 3

ALLOWED_CATEGORIES = ["Midi pyrénées", "Faits divers", "Société", "Monde", "Medias"]

HEADERS_WP = {"User-Agent": "AriegeActuBot/1.0"}
HEADERS_RSS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

FREE_OPENROUTER_MODELS = [
    "openrouter/free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "qwen/qwen-2.5-72b-instruct:free",
    "mistralai/mistral-small-3.1-24b-instruct:free"
]

LOCAL_LOCATIONS = [
    "Foix", "Pamiers", "Saint-Girons", "Lavelanet",
    "Tarascon-sur-Ariège", "Tarascon", "Mazères", "Mazeres",
    "Ax-les-Thermes", "Mirepoix", "Saverdun", "Plateau de Beille",
    "Couserans", "Toulouse", "Blagnac", "Ariège"
]

RSS_SOURCES_BY_CATEGORY = {
    "Midi pyrénées": [
        "https://news.google.com/rss/search?q=Ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=Foix+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=Pamiers+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=Saint-Girons+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=Lavelanet+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=Tarascon-sur-Ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=Ax-les-Thermes+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=midi+pyrenees+actualite+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ],
    "Faits divers": [
        "https://news.google.com/rss/search?q=faits+divers+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=(accident+OR+incendie+OR+gendarmerie+OR+tribunal)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=(secours+OR+pompiers+OR+police)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ],
    "Société": [
        "https://news.google.com/rss/search?q=(societe+OR+emploi+OR+ecole+OR+hopital)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=(environnement+OR+montagne+OR+patrimoine)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=conseil+departemental+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ],
    "Monde": [
        "https://news.google.com/rss/search?q=actualite+internationale+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ],
    "Medias": [
        "https://news.google.com/rss/search?q=(media+OR+television+OR+radio+OR+presse)+occitanie+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ]
}

CACHED_WORKING_MODEL = None


def clean_source_title(raw_title):
    for separator in [" - ", " | ", " – "]:
        if separator in raw_title:
            raw_title = raw_title.rsplit(separator, 1)[0]
    return raw_title.strip()


def sort_entries_by_recency(entries):
    def entry_timestamp(entry):
        parsed = entry.get("published_parsed") or entry.get("updated_parsed")
        if parsed:
            try:
                return calendar.timegm(parsed)
            except Exception:
                return 0
        return 0
    return sorted(entries, key=entry_timestamp, reverse=True)


def normalize_category(category_name):
    if category_name in ALLOWED_CATEGORIES:
        return category_name
    for cat in ALLOWED_CATEGORIES:
        if cat.lower() == str(category_name).strip().lower():
            return cat
    return "Midi pyrénées"


def get_already_published_titles():
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts?per_page=100&status=any",
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP,
            timeout=15
        )
        if res.status_code == 200:
            return [post["title"]["rendered"].lower() for post in res.json()]
    except Exception as e:
        print(f"    [Erreur Titres] {e}")
    return []


def is_already_published(clean_title, existing_titles):
    title_lower = clean_title.lower().strip()
    if any(title_lower == existing for existing in existing_titles):
        return True

    stop_words = {
        "ariège", "ariege", "dans", "pour", "avec", "sans",
        "plus", "entre", "après", "avant", "cette", "leurs"
    }
    sig_words = [
        re.sub(r"[^\w]", "", w)
        for w in title_lower.split()
        if len(re.sub(r"[^\w]", "", w)) >= 5 and re.sub(r"[^\w]", "", w) not in stop_words
    ]
    if len(sig_words) >= 2:
        for existing in existing_titles:
            matches = sum(1 for w in sig_words[:4] if w in existing)
            if matches >= min(3, len(sig_words)):
                return True
    return False


def get_recent_posts_for_internal_linking():
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts?per_page=5&status=publish",
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP,
            timeout=15
        )
        if res.status_code == 200:
            return [{"title": p["title"]["rendered"], "link": p["link"]} for p in res.json()]
    except Exception as e:
        print(f"    [Erreur Maillage] {e}")
    return []


def get_or_create_category(category_name):
    category_name = normalize_category(category_name)
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/categories",
            params={"search": category_name},
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP,
            timeout=15
        )
        if res.status_code == 200:
            for cat in res.json():
                if cat["name"].lower() == category_name.lower():
                    return cat["id"]

        create_res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/categories",
            json={"name": category_name},
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP,
            timeout=15
        )
        if create_res.status_code == 201:
            return create_res.json()["id"]
    except Exception as e:
        print(f"    [Erreur Catégorie] {e}")
    return 1


def get_or_create_tag(tag_name):
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/tags",
            params={"search": tag_name},
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP,
            timeout=15
        )
        if res.status_code == 200:
            for tag in res.json():
                if tag["name"].lower() == tag_name.lower():
                    return tag["id"]

        create_res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/tags",
            json={"name": tag_name},
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP,
            timeout=15
        )
        if create_res.status_code == 201:
            return create_res.json()["id"]
    except Exception as e:
        print(f"    [Erreur Tag] {e}")
    return None


def detect_locations(text):
    plain_text = BeautifulSoup(text, "html.parser").get_text(" ")
    found = []
    for loc in LOCAL_LOCATIONS:
        pattern = r"\b" + re.escape(loc) + r"\b"
        if re.search(pattern, plain_text, re.IGNORECASE):
            normalized = "Mazères" if loc.lower() == "mazeres" else loc
            if normalized not in found:
                found.append(normalized)
    return found


def parse_json_safely(raw_text):
    cleaned = (raw_text or "").strip()
    if not cleaned:
        raise ValueError("Réponse vide reçue (0 caractère)")

    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()

    start_idx = cleaned.find("{")
    end_idx = cleaned.rfind("}")
    if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
        cleaned = cleaned[start_idx:end_idx + 1]

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        fixed = re.sub(r'(?<!\\)\r?\n', '\\n', cleaned)
        return json.loads(fixed)


def rewrite_article_seo(title, summary, site_url, recent_posts, target_category):
    global CACHED_WORKING_MODEL

    if recent_posts:
        posts_list_str = "\n".join([f'- Titre : "{p["title"]}" | Lien : {p["link"]}' for p in recent_posts])
        linking_instructions = f"""
    - MAILLAGE INTERNE EN CITATION & ITALIQUE OBLIGATOIRE : Insère obligatoirement dans le corps de l'article HTML un bloc de citation <blockquote> avec le texte et le lien en ITALIQUE (balise <em>) mettant en avant un article connexe parmi cette liste :
    {posts_list_str}
    Exemple exact de format attendu : <blockquote style="font-size: 18px;"><em>À lire aussi : <a href="URL_DE_L_ARTICLE">Titre exact de l'article</a></em></blockquote>
    """
    else:
        linking_instructions = f"""
    - MAILLAGE INTERNE EN CITATION & ITALIQUE OBLIGATOIRE : Insère un bloc de citation <blockquote style="font-size: 18px;"><em>À lire aussi : <a href="{site_url}">Toute l'actualité sur Actu TV 09</a></em></blockquote>.
    """

    prompt = f"""
    Tu es un journaliste d'investigation et d'actualité locale chevronné en Ariège (09) et Midi-Pyrénées pour le média Actu TV 09.
    À partir de cette information de base :
    Titre : {title}
    Résumé : {summary}

    Rédige un article d'actualité extrêmement détaillé, fouillé, rigoureux et original, sans aucun plagiat ni répétition abusive.

    Règles de précision, de mise en forme et SEO avancées :
    - INTERDICTION ABSOLUE : Ne cite jamais le nom d'un autre média ou journal concurrent.
    - CHAPÔ (INTRODUCTION) : Commence obligatoirement par un paragraphe de chapô en GRAS et en taille 18px (<p style="font-size: 18px; line-height: 1.6;"><strong>Résumé percutant et détaillé de l'événement.</strong></p>).
    - POINTS CLÉS ("L'ESSENTIEL") : Juste après le chapô, insère une liste à puces de 4 points précis : <ul style="font-size: 18px; line-height: 1.6;"><li>Point 1</li><li>Point 2</li><li>Point 3</li><li>Point 4</li></ul>.
    - STRUCTURE & SECONDE IMAGE : Utilise au moins DEUX sous-titres <h2>. Place le marqueur textuel exact [IMAGE_2] juste après le premier sous-titre <h2>.
    - ENCADRÉ PRATIQUE LOCAL : Insère un encadré stylisé : <div style="background: #f4f6f8; border-left: 4px solid #0073aa; padding: 15px; margin: 20px 0; font-size: 18px;"><strong>Point pratique / Météo & Circulation en Ariège :</strong> [Détails pratiques]</div>.
    - TAILLE DE TEXTE : Tous les paragraphes du corps de texte doivent utiliser la balise <p style="font-size: 18px; line-height: 1.6;">.
    - DONNÉES STRUCTURÉES (SCHEMA.ORG) : À la toute fin du HTML, ajoute un bloc JSON-LD valide : <script type="application/ld+json">{{"@context": "[https://schema.org](https://schema.org)", "@type": "NewsArticle", "headline": "TITRE_ARTICLE", "description": "META_DESCRIPTION"}}</script>.
    - LONGUEUR IMPÉRATIVE : L'article doit impérativement faire entre 500 et 800 mots.

    {linking_instructions}

    - Réponds UNIQUEMENT sous forme d'un objet JSON strict contenant exactement ces clés :
      "titre_seo": "Titre percutant de 45 à 60 caractères max",
      "slug_url": "url-courte",
      "meta_description": "Extrait SEO de 145 à 155 caractères",
      "mots_cles_seo": ["Ariège", "Actualité locale", "Sujet principal"],
      "contenu_html": "Corps en HTML intégrant chapô, liste à puces, h2, balise [IMAGE_2], paragraphes 18px, encadré pratique, blockquote et script ld+json",
      "mot_cle_photo": "2 mots-clés en anglais",
      "mot_cle_photo_2": "2 mots-clés en anglais",
      "nom_categorie": "{target_category}"
    """

    openrouter_url = "https://openrouter.ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": site_url,
        "X-Title": "Actu TV 09 Bot"
    }

    models_to_try = [CACHED_WORKING_MODEL] if CACHED_WORKING_MODEL else []
    for m in FREE_OPENROUTER_MODELS:
        if m not in models_to_try:
            models_to_try.append(m)

    last_error = ""
    response = None

    for model_name in models_to_try:
        payload = {
            "model": model_name,
            "max_tokens": 2500,
            "messages": [
                {"role": "system", "content": "Tu réponds uniquement avec un objet JSON valide et complet, sans texte avant ou après."},
                {"role": "user", "content": prompt}
            ],
            "response_format": {"type": "json_object"}
        }

        try:
            response = requests.post(
                openrouter_url,
                headers=headers,
                json=payload,
                timeout=60
            )
        except Exception as e:
            last_error = f"Erreur réseau sur {model_name}: {e}"
            continue

        if response.status_code == 200:
            data = response.json()
            try:
                content_str = (data["choices"][0]["message"]["content"] or "").strip()
            except Exception as e:
                last_error = f"Structure de réponse inattendue sur {model_name}: {e}"
                if CACHED_WORKING_MODEL == model_name:
                    CACHED_WORKING_MODEL = None
                continue

            if not content_str:
                last_error = f"Réponse vide (0 caractère) sur {model_name}"
                print(f"    [Avertissement] Réponse vide sur {model_name}, essai du modèle suivant...")
                if CACHED_WORKING_MODEL == model_name:
                    CACHED_WORKING_MODEL = None
                time.sleep(2)
                continue

            try:
                parsed = parse_json_safely(content_str)
                if CACHED_WORKING_MODEL != model_name:
                    CACHED_WORKING_MODEL = model_name
                    print(f"    [Modèle OpenRouter actif] : {model_name}")
                return parsed
            except json.JSONDecodeError as e:
                last_error = f"JSON tronqué ou invalide sur {model_name}: {e}"
                print(f"    [Avertissement] JSON incomplet sur {model_name}, essai du modèle suivant...")
                if CACHED_WORKING_MODEL == model_name:
                    CACHED_WORKING_MODEL = None
                time.sleep(2)
                continue

        elif response.status_code in (400, 404, 429, 502, 503):
            last_error = f"HTTP {response.status_code} sur {model_name}"
            if CACHED_WORKING_MODEL == model_name:
                CACHED_WORKING_MODEL = None
            time.sleep(2)
            continue
        else:
            raise RuntimeError(f"OpenRouter HTTP {response.status_code} ({model_name}) : {response.text[:300]}")

    detail = response.text[:300] if response is not None else ""
    raise RuntimeError(f"Aucun modèle OpenRouter disponible. Dernière erreur : {last_error} | Détail : {detail}")


def upload_unsplash_image(keyword, alt_description):
    search_url = "https://api.unsplash.com/search/photos"
    keywords_to_try = [keyword, "pyrenees landscape", "mountains nature", "french Pyrenees"]

    photo = None
    for kw in keywords_to_try:
        if not kw:
            continue
        try:
            res = requests.get(
                search_url,
                params={"query": kw, "per_page": 1, "orientation": "landscape", "client_id": UNSPLASH_ACCESS_KEY},
                timeout=15
            ).json()
            if res.get("results"):
                photo = res["results"][0]
                break
        except Exception:
            continue

    if not photo:
        img_url = "https://images.unsplash.com/photo-1506744038136-46273834b3fb"
        photographer = "Unsplash"
        photographer_url = "https://unsplash.com"
    else:
        img_url = photo["urls"]["regular"]
        photographer = photo["user"]["name"]
        photographer_url = photo["user"]["links"]["html"]
        try:
            requests.get(photo["links"]["download_location"], params={"client_id": UNSPLASH_ACCESS_KEY}, timeout=15)
        except Exception:
            pass

    try:
        img_data = requests.get(img_url, timeout=20).content
        media_res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/media",
            headers={**HEADERS_WP, "Content-Disposition": "attachment; filename=actu-ariege.jpg", "Content-Type": "image/jpeg"},
            data=img_data,
            auth=(WP_USER, WP_APP_PASS),
            timeout=25
        )

        if media_res.status_code == 201:
            media_id = media_res.json()["id"]
            caption = f'Photo : <a href="{photographer_url}?utm_source=ariege_actu&utm_medium=referral" target="_blank" rel="noopener">{photographer}</a> / Unsplash'
            requests.post(
                f"{WP_URL}/wp-json/wp/v2/media/{media_id}",
                json={"alt_text": alt_description, "caption": caption},
                auth=(WP_USER, WP_APP_PASS),
                headers=HEADERS_WP,
                timeout=15
            )
            return media_id, img_url
    except Exception as e:
        print(f"    [Erreur Image Unsplash] {e}")

    return None, None


def run():
    existing_titles = get_already_published_titles()
    recent_posts = get_recent_posts_for_internal_linking()
    published_per_category = defaultdict(int)
    articles_created = 0

    for category_name in ALLOWED_CATEGORIES:
        if published_per_category[category_name] >= MAX_ARTICLES_PER_CATEGORY:
            continue

        print(f"\n=== Veille catégorie : {category_name} ===")
        candidates = []

        for rss_url in RSS_SOURCES_BY_CATEGORY.get(category_name, []):
            try:
                resp = requests.get(rss_url, headers=HEADERS_RSS, timeout=15)
                feed = feedparser.parse(resp.content)
                candidates.extend(feed.entries[:ENTRIES_PER_FEED])
            except Exception as e:
                print(f"    [Erreur flux] {e}")

        sorted_candidates = sort_entries_by_recency(candidates)
        seen_in_cycle = set()
        published_for_this_cat = False

        for entry in sorted_candidates:
            clean_title = clean_source_title(entry.title)
            title_key = clean_title.lower()

            if title_key in seen_in_cycle:
                continue
            seen_in_cycle.add(title_key)

            if is_already_published(clean_title, existing_titles):
                print(f"    [Déjà publié - ignoré] {clean_title}")
                continue

            summary_raw = entry.get("summary", entry.get("description", clean_title))
            clean_summary = BeautifulSoup(summary_raw, "html.parser").get_text().strip() or clean_title

            print(f"    [Nouvel article détecté -> Rédaction] {clean_title}")
            try:
                article = rewrite_article_seo(clean_title, clean_summary, WP_URL, recent_posts, category_name)
                cat_id = get_or_create_category(category_name)

                tag_ids = []
                tags_list = article.get("mots_cles_seo", ["Ariège", "Actualité locale"])
                for t_name in (tags_list if isinstance(tags_list, list) else ["Ariège"]):
                    if t_name and isinstance(t_name, str):
                        t_id = get_or_create_tag(t_name.strip())
                        if t_id and t_id not in tag_ids:
                            tag_ids.append(t_id)

                content_html = article.get("contenu_html", "")
                for loc_tag in detect_locations(content_html + " " + clean_title)[:3]:
                    loc_id = get_or_create_tag(loc_tag)
                    if loc_id and loc_id not in tag_ids:
                        tag_ids.append(loc_id)

                media_id, _ = upload_unsplash_image(
                    article.get("mot_cle_photo", "pyrenees landscape"),
                    article.get("titre_seo", clean_title)
                )
                _, image_url_2 = upload_unsplash_image(
                    article.get("mot_cle_photo_2", "pyrenees nature"),
                    article.get("titre_seo", clean_title)
                )

                titre_final = article.get("titre_seo") or clean_title

                if image_url_2 and "[IMAGE_2]" in content_html:
                    img_tag_html = f'<figure style="margin: 25px 0;"><img src="{image_url_2}" alt="{titre_final}" style="width: 100%; border-radius: 8px;" /><figcaption style="font-size: 14px; text-align: center; color: #666; margin-top: 5px;">Illustration thématique - Actu TV 09</figcaption></figure>'
                    content_html = content_html.replace("[IMAGE_2]", img_tag_html)

                focus_keyword = tags_list[0] if tags_list else "Ariège"

                post_data = {
                    "title": titre_final,
                    "slug": article.get("slug_url", "actu-ariege"),
                    "excerpt": article.get("meta_description", ""),
                    "content": content_html,
                    "status": "publish",
                    "featured_media": media_id,
                    "categories": [cat_id],
                    "tags": tag_ids,
                    "meta": {
                        "_surerank_keyword": focus_keyword,
                        "surerank_keyword": focus_keyword,
                        "focus_keyword": focus_keyword
                    }
                }

                res = requests.post(
                    f"{WP_URL}/wp-json/wp/v2/posts",
                    json=post_data,
                    auth=(WP_USER, WP_APP_PASS),
                    headers=HEADERS_WP,
                    timeout=20
                )

                if res.status_code == 201:
                    created_post = res.json()
                    published_per_category[category_name] += 1
                    articles_created += 1
                    existing_titles.append(titre_final.lower())
                    existing_titles.append(title_key)
                    if "link" in created_post:
                        recent_posts = [{"title": titre_final, "link": created_post["link"]}] + recent_posts[:4]
                    print(f"    [SUCCÈS #{articles_created} | {category_name}] {titre_final}")
                    published_for_this_cat = True
                    time.sleep(5)
                    break
                else:
                    print(f"    [ERREUR WP {res.status_code}] : {res.text}")
            except Exception as e:
                print(f"    [ERREUR TRAITEMENT] : {e}")
                traceback.print_exc()

        if not published_for_this_cat:
            print(f"    [Rien de nouveau] Aucun nouvel article à publier pour '{category_name}'.")

    print(f"\nCycle terminé : {articles_created} nouvel(aux) article(s) publié(s).")


if __name__ == "__main__":
    run()
