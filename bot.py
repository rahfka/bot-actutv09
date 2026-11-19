import os
import re
import json
import time
import calendar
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
ENTRIES_PER_FEED = 2

ALLOWED_CATEGORIES = ["Midi pyrénées", "Faits divers", "Société", "Monde", "Medias"]

HEADERS_WP = {"User-Agent": "AriegeActuBot/1.0"}
HEADERS_RSS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

FREE_OPENROUTER_MODELS = [
    "openrouter/free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "deepseek/deepseek-r1-0528:free",
    "google/gemma-3-12b-it:free",
    "qwen/qwen3-235b-a22b:free"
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
        "https://news.google.com/rss/search?q=midi+pyrenees+actualite+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ],
    "Faits divers": [
        "https://news.google.com/rss/search?q=faits+divers+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=(accident+OR+incendie+OR+gendarmerie+OR+tribunal)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ],
    "Société": [
        "https://news.google.com/rss/search?q=(societe+OR+emploi+OR+ecole+OR+hopital)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
        "https://news.google.com/rss/search?q=(environnement+OR+montagne+OR+patrimoine)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ],
    "Monde": [
        "https://news.google.com/rss/search?q=actualite+internationale+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ],
    "Medias": [
        "https://news.google.com/rss/search?q=(media+OR+television+OR+radio+OR+presse)+occitanie+when:24h&hl=fr&gl=FR&ceid=FR:fr"
    ]
}

CACHED_WORKING_MODEL = None
DEAD_FREE_MODELS = set()


def clean_source_title(raw_title):
    for sep in [" - ", " | ", " – "]:
        if sep in raw_title:
            raw_title = raw_title.rsplit(sep, 1)[0]
    return raw_title.strip()


def sort_entries_by_recency(entries):
    def ts(entry):
        parsed = entry.get("published_parsed") or entry.get("updated_parsed")
        if parsed:
            try:
                return calendar.timegm(parsed)
            except Exception:
                return 0
        return 0
    return sorted(entries, key=ts, reverse=True)


def normalize_category(cat_name):
    if cat_name in ALLOWED_CATEGORIES:
        return cat_name
    for cat in ALLOWED_CATEGORIES:
        if cat.lower() == str(cat_name).strip().lower():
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
            return [p["title"]["rendered"].lower() for p in res.json()]
    except Exception as e:
        print(f"    [Erreur Titres] {e}")
    return []


def is_already_published(clean_title, existing_titles):
    title_lower = clean_title.lower().strip()
    if any(title_lower == ex for ex in existing_titles):
        return True
    stop_words = {"ariège", "ariege", "dans", "pour", "avec", "sans", "plus", "entre", "après", "avant", "cette", "leurs"}
    sig_words = [
        re.sub(r"[^\w]", "", w)
        for w in title_lower.split()
        if len(re.sub(r"[^\w]", "", w)) >= 5 and re.sub(r"[^\w]", "", w) not in stop_words
    ]
    if len(sig_words) >= 2:
        for ex in existing_titles:
            if sum(1 for w in sig_words[:4] if w in ex) >= min(3, len(sig_words)):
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


def get_or_create_taxonomy(endpoint, name):
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/{endpoint}",
            params={"search": name},
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP,
            timeout=15
        )
        if res.status_code == 200:
            for item in res.json():
                if item["name"].lower() == name.lower():
                    return item["id"]
        create_res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/{endpoint}",
            json={"name": name},
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP,
            timeout=15
        )
        if create_res.status_code == 201:
            return create_res.json()["id"]
    except Exception as e:
        print(f"    [Erreur {endpoint}] {e}")
    return 1 if endpoint == "categories" else None


def detect_locations(text):
    plain = BeautifulSoup(text, "html.parser").get_text(" ")
    found = []
    for loc in LOCAL_LOCATIONS:
        if re.search(r"\b" + re.escape(loc) + r"\b", plain, re.IGNORECASE):
            norm = "Mazères" if loc.lower() == "mazeres" else loc
            if norm not in found:
                found.append(norm)
    return found


def parse_json_safely(raw_text):
    cleaned = (raw_text or "").strip()
    if not cleaned:
        raise ValueError("Réponse vide (0 caractère)")
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start:end + 1]
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return json.loads(re.sub(r"(?<!\\)\r?\n", "\\n", cleaned))


def rewrite_article_seo(title, summary, site_url, recent_posts, target_category):
    global CACHED_WORKING_MODEL, DEAD_FREE_MODELS

    if recent_posts:
        posts_str = "\n".join([f'- Titre : "{p["title"]}" | Lien : {p["link"]}' for p in recent_posts])
        linking = f"""
    - MAILLAGE INTERNE EN CITATION & ITALIQUE OBLIGATOIRE : Insère dans le corps HTML un bloc <blockquote> avec texte et lien en italique <em> :
    {posts_str}
    Format : <blockquote style="font-size: 18px;"><em>À lire aussi : <a href="URL_DE_L_ARTICLE">Titre exact de l'article</a></em></blockquote>
    """
    else:
        linking = f"""
    - MAILLAGE INTERNE EN CITATION & ITALIQUE OBLIGATOIRE : Insère <blockquote style="font-size: 18px;"><em>À lire aussi : <a href="{site_url}">Toute l'actualité sur Actu TV 09</a></em></blockquote>.
    """

    prompt = f"""
    Tu es journaliste d'investigation et d'actualité locale en Ariège (09) et Midi-Pyrénées pour Actu TV 09.
    Titre : {title}
    Résumé : {summary}

    Rédige un article original, détaillé et rigoureux de 500 à 800 mots, sans plagiat ni répétition abusive.

    Règles strictes :
    - Ne cite jamais le nom d'un autre média ou journal concurrent.
    - Chapô en gras et 18px : <p style="font-size: 18px; line-height: 1.6;"><strong>Résumé détaillé de l'événement.</strong></p>
    - Liste "L'ESSENTIEL" juste après le chapô : <ul style="font-size: 18px; line-height: 1.6;"><li>Point 1</li><li>Point 2</li><li>Point 3</li><li>Point 4</li></ul>
    - Au moins deux sous-titres <h2>. Place le marqueur exact [IMAGE_2] juste après le premier <h2>.
    - Encadré pratique : <div style="background: #f4f6f8; border-left: 4px solid #0073aa; padding: 15px; margin: 20px 0; font-size: 18px;"><strong>Point pratique / Météo & Circulation en Ariège :</strong> [Détails pratiques]</div>
    - Tous les paragraphes du corps : <p style="font-size: 18px; line-height: 1.6;">
    - À la fin du HTML : <script type="application/ld+json">{{"@context": "[https://schema.org](https://schema.org)", "@type": "NewsArticle", "headline": "TITRE_ARTICLE", "description": "META_DESCRIPTION"}}</script>
    - Longueur : entre 500 et 800 mots.
    {linking}

    Réponds UNIQUEMENT avec un objet JSON strict :
    {{
      "titre_seo": "Titre percutant de 45 à 60 caractères max",
      "slug_url": "url-courte",
      "meta_description": "Extrait SEO de 145 à 155 caractères",
      "mots_cles_seo": ["Ariège", "Actualité locale", "Sujet principal"],
      "contenu_html": "HTML complet",
      "mot_cle_photo": "2 mots-clés en anglais",
      "mot_cle_photo_2": "2 mots-clés en anglais",
      "nom_categorie": "{target_category}"
    }}
    """

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json",
        "HTTP-Referer": site_url,
        "X-Title": "Actu TV 09 Bot"
    }

    candidates = []
    if CACHED_WORKING_MODEL and CACHED_WORKING_MODEL not in DEAD_FREE_MODELS:
        candidates.append(CACHED_WORKING_MODEL)
    for m in FREE_OPENROUTER_MODELS:
        if m not in candidates and m not in DEAD_FREE_MODELS:
            candidates.append(m)

    last_error = ""
    for model_name in candidates:
        try:
            res = requests.post(
                "[https://openrouter.ai/api/v1/chat/completions](https://openrouter.ai/api/v1/chat/completions)",
                headers=headers,
                json={
                    "model": model_name,
                    "max_tokens": 2500,
                    "messages": [
                        {"role": "system", "content": "Réponds uniquement en JSON valide, sans texte autour."},
                        {"role": "user", "content": prompt}
                    ]
                },
                timeout=45
            )
        except Exception as e:
            last_error = f"Réseau {model_name}: {e}"
            continue

        if res.status_code == 200:
            try:
                content = (res.json()["choices"][0]["message"]["content"] or "").strip()
                parsed = parse_json_safely(content)
                CACHED_WORKING_MODEL = model_name
                print(f"    [Modèle actif] {model_name}")
                return parsed
            except Exception as e:
                last_error = f"Réponse invalide {model_name}: {e}"
                if CACHED_WORKING_MODEL == model_name:
                    CACHED_WORKING_MODEL = None
                continue
        elif res.status_code == 404:
            DEAD_FREE_MODELS.add(model_name)
            if CACHED_WORKING_MODEL == model_name:
                CACHED_WORKING_MODEL = None
            last_error = f"HTTP 404 (retiré du gratuit) {model_name}"
            print(f"    [Modèle ignoré 404] {model_name}")
            continue
        elif res.status_code in (400, 429, 502, 503):
            last_error = f"HTTP {res.status_code} {model_name}"
            if CACHED_WORKING_MODEL == model_name:
                CACHED_WORKING_MODEL = None
            time.sleep(1)
            continue
        else:
            raise RuntimeError(f"OpenRouter HTTP {res.status_code} ({model_name}) : {res.text[:250]}")

    raise RuntimeError(f"Aucun modèle OpenRouter disponible ({last_error})")


def upload_unsplash_image(keyword, alt_description):
    for kw in [keyword, "pyrenees landscape", "mountains nature"]:
        if not kw:
            continue
        try:
            res = requests.get(
                "[https://api.unsplash.com/search/photos](https://api.unsplash.com/search/photos)",
                params={"query": kw, "per_page": 1, "orientation": "landscape", "client_id": UNSPLASH_ACCESS_KEY},
                timeout=15
            ).json()
            if res.get("results"):
                photo = res["results"][0]
                img_url = photo["urls"]["regular"]
                photographer = photo["user"]["name"]
                photographer_url = photo["user"]["links"]["html"]
                try:
                    requests.get(photo["links"]["download_location"], params={"client_id": UNSPLASH_ACCESS_KEY}, timeout=10)
                except Exception:
                    pass
                break
        except Exception:
            continue
    else:
        img_url = "[https://images.unsplash.com/photo-1506744038136-46273834b3fb](https://images.unsplash.com/photo-1506744038136-46273834b3fb)"
        photographer = "Unsplash"
        photographer_url = "[https://unsplash.com](https://unsplash.com)"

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
        print(f"    [Erreur Image] {e}")
    return None, None


def run():
    existing_titles = get_already_published_titles()
    recent_posts = get_recent_posts_for_internal_linking()
    published_per_category = defaultdict(int)
    articles_created = 0

    for category_name in ALLOWED_CATEGORIES:
        if published_per_category[category_name] >= MAX_ARTICLES_PER_CATEGORY:
            continue

        print(f"\n=== Veille : {category_name} ===")
        candidates = []
        for rss_url in RSS_SOURCES_BY_CATEGORY.get(category_name, []):
            try:
                resp = requests.get(rss_url, headers=HEADERS_RSS, timeout=15)
                feed = feedparser.parse(resp.content)
                candidates.extend(feed.entries[:ENTRIES_PER_FEED])
            except Exception as e:
                print(f"    [Erreur flux] {e}")

        seen = set()
        published_in_cat = False

        for entry in sort_entries_by_recency(candidates):
            clean_title = clean_source_title(entry.title)
            key = clean_title.lower()
            if key in seen:
                continue
            seen.add(key)

            if is_already_published(clean_title, existing_titles):
                print(f"    [Déjà publié] {clean_title}")
                continue

            summary_raw = entry.get("summary", entry.get("description", clean_title))
            clean_summary = BeautifulSoup(summary_raw, "html.parser").get_text().strip() or clean_title

            print(f"    [Nouveau -> Rédaction] {clean_title}")
            try:
                article = rewrite_article_seo(clean_title, clean_summary, WP_URL, recent_posts, category_name)
                cat_id = get_or_create_category(category_name)

                tag_ids = []
                tags_list = article.get("mots_cles_seo", ["Ariège", "Actualité locale"])
                for t in (tags_list if isinstance(tags_list, list) else ["Ariège"]):
                    if isinstance(t, str) and t.strip():
                        tid = get_or_create_taxonomy("tags", t.strip())
                        if tid and tid not in tag_ids:
                            tag_ids.append(tid)

                content_html = article.get("contenu_html", "")
                for loc in detect_locations(content_html + " " + clean_title)[:3]:
                    lid = get_or_create_taxonomy("tags", loc)
                    if lid and lid not in tag_ids:
                        tag_ids.append(lid)

                media_id, _ = upload_unsplash_image(article.get("mot_cle_photo", "pyrenees landscape"), article.get("titre_seo", clean_title))
                _, image_url_2 = upload_unsplash_image(article.get("mot_cle_photo_2", "pyrenees nature"), article.get("titre_seo", clean_title))

                titre_final = article.get("titre_seo") or clean_title
                if image_url_2 and "[IMAGE_2]" in content_html:
                    img_html = f'<figure style="margin: 25px 0;"><img src="{image_url_2}" alt="{titre_final}" style="width: 100%; border-radius: 8px;" /><figcaption style="font-size: 14px; text-align: center; color: #666; margin-top: 5px;">Illustration thématique - Actu TV 09</figcaption></figure>'
                    content_html = content_html.replace("[IMAGE_2]", img_html)

                focus_kw = tags_list[0] if tags_list else "Ariège"
                res = requests.post(
                    f"{WP_URL}/wp-json/wp/v2/posts",
                    json={
                        "title": titre_final,
                        "slug": article.get("slug_url", "actu-ariege"),
                        "excerpt": article.get("meta_description", ""),
                        "content": content_html,
                        "status": "publish",
                        "featured_media": media_id,
                        "categories": [cat_id],
                        "tags": tag_ids,
                        "meta": {
                            "_surerank_keyword": focus_kw,
                            "surerank_keyword": focus_kw,
                            "focus_keyword": focus_kw
                        }
                    },
                    auth=(WP_USER, WP_APP_PASS),
                    headers=HEADERS_WP,
                    timeout=20
                )

                if res.status_code == 201:
                    created = res.json()
                    published_per_category[category_name] += 1
                    articles_created += 1
                    existing_titles.extend([titre_final.lower(), key])
                    if "link" in created:
                        recent_posts = [{"title": titre_final, "link": created["link"]}] + recent_posts[:4]
                    print(f"    [SUCCÈS #{articles_created} | {category_name}] {titre_final}")
                    published_in_cat = True
                    time.sleep(3)
                else:
                    print(f"    [ERREUR WP {res.status_code}] {res.text[:200]}")
                break
            except Exception as e:
                print(f"    [ERREUR TRAITEMENT] {e}")
                break

        if not published_in_cat:
            print(f"    [Rien de nouveau] Aucun article publié pour '{category_name}'.")

    print(f"\nCycle terminé : {articles_created} article(s) publié(s).")


if __name__ == "__main__":
    run()
