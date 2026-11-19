import os
import re
import json
import time
import calendar
import traceback
from collections import defaultdict
from urllib.parse import quote_plus

import feedparser
import requests
from bs4 import BeautifulSoup

WP_URL = os.environ["WP_URL"].strip().strip("[]").rstrip("/")
WP_USER = os.environ["WP_USER"].strip()
WP_APP_PASS = os.environ["WP_APP_PASS"].strip()
OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"].strip()
UNSPLASH_ACCESS_KEY = os.environ["UNSPLASH_ACCESS_KEY"].strip()

# Uniquement le dernier article le plus récent par flux, et quota maîtrisé
MAX_ARTICLES_PER_CATEGORY = 2
ENTRIES_PER_FEED = 1

ALLOWED_CATEGORIES = ["Midi pyrénées", "Faits divers", "Société", "Monde", "Medias"]

HEADERS_WP = {"User-Agent": "AriegeActuBot/1.0"}
HEADERS_RSS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

LOCAL_LOCATIONS = [
    "Foix", "Pamiers", "Saint-Girons", "Lavelanet",
    "Tarascon-sur-Ariège", "Tarascon", "Mazères", "Mazeres",
    "Ax-les-Thermes", "Mirepoix", "Saverdun", "Plateau de Beille",
    "Couserans", "Toulouse", "Blagnac", "Ariège"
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
    "https://news.google.com/rss/search?q=faits+divers+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=(accident+OR+incendie+OR+gendarmerie+OR+tribunal)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=(secours+OR+pompiers+OR+police)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=(societe+OR+emploi+OR+ecole+OR+hopital)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=(environnement+OR+montagne+OR+patrimoine)+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=actualite+internationale+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=(media+OR+television+OR+radio+OR+presse)+occitanie+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=midi+pyrenees+actualite+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=conseil+departemental+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr"
]

OPENROUTER_FREE_MODELS = [
    "meta-llama/llama-3.3-70b-instruct:free",
    "qwen/qwen-2.5-72b-instruct:free",
    "mistralai/mistral-small-3.1-24b-instruct:free",
    "google/gemma-3-27b-it:free",
    "openrouter/free"
]

CACHED_OPENROUTER_MODEL = None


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
            f"{WP_URL}/wp-json/wp/v2/posts?per_page=50&status=any",
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP,
            timeout=15
        )
        if res.status_code == 200:
            return [post["title"]["rendered"].lower() for post in res.json()]
    except Exception as e:
        print(f"    [Erreur Titres] {e}")
    return []


def get_recent_posts_for_internal_linking():
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts?per_page=5&status=any",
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


def build_local_tags_block(content_html, site_url, category_name, tags_list):
    locations = detect_locations(content_html)
    links_html = []

    for loc in locations[:3]:
        search_url = f"{site_url}/?s={quote_plus(loc)}"
        links_html.append(
            f"<li>Retrouvez toute l'actualité à <a href='{search_url}' title='Actualités {loc}'><strong>{loc}</strong></a> et sur le secteur.</li>"
        )

    if not links_html and tags_list:
        for kw in tags_list[:2]:
            if isinstance(kw, str) and kw.strip():
                search_url = f"{site_url}/?s={quote_plus(kw.strip())}"
                links_html.append(
                    f"<li>Consultez d'autres articles autour de <a href='{search_url}'><strong>{kw.strip()}</strong></a>.</li>"
                )

    cat_search_url = f"{site_url}/?s={quote_plus(category_name)}"
    links_html.append(
        f"<li>Explorez la rubrique <a href='{cat_search_url}'><strong>{category_name}</strong></a> et le <a href='{site_url}/'>fil d'actualité complet</a>.</li>"
    )

    return f"""
<div class="actutv09-local-hub" style="background:#f8fafc;border:1px solid #e2e8f0;border-left:4px solid #0073aa;border-radius:8px;padding:18px;margin:24px 0;font-size:17px;line-height:1.5;">
<p style="margin:0 0 10px 0;font-weight:700;color:#0f172a;">📍 Repères &amp; dossiers liés sur Actu TV 09</p>
<ul style="margin:0;padding-left:20px;color:#334155;">
{''.join(links_html)}
</ul>
</div>
"""


def append_block_before_schema(html_content, block_html):
    json_ld_pattern = re.compile(
        r'(\s*<script\s+type=["\']application/ld\+json["\'][^>]*>.*?</script>\s*)$',
        re.IGNORECASE | re.DOTALL
    )
    match = json_ld_pattern.search(html_content)
    if match:
        return html_content[:match.start()] + block_html + match.group(1)
    return html_content + block_html


def parse_json_safely(raw_text):
    cleaned = (raw_text or "").strip()
    if not cleaned:
        raise ValueError("Réponse vide reçue (0 caractère)")
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if match:
        cleaned = match.group(0)
    return json.loads(cleaned)


def rewrite_article_seo(title, summary, site_url, recent_posts):
    global CACHED_OPENROUTER_MODEL

    linking_instructions = ""
    if recent_posts:
        posts_list_str = "\n".join([f"- Titre : \"{p['title']}\" | Lien : {p['link']}" for p in recent_posts])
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
    À partir de cette information de base :
    Titre : {title}
    Résumé : {summary}

    Rédige un article d'actualité extrêmement détaillé, fouillé, rigoureux et original, sans aucun plagiat.

    Règles de précision, de mise en forme et SEO avancées :
    - INTERDICTION ABSOLUE : Ne cite jamais le nom d'un autre média ou journal concurrent.
    - CHAPÔ (INTRODUCTION) : Commence obligatoirement par un paragraphe de chapô en GRAS et en taille 18px (<p style="font-size: 18px; line-height: 1.6;"><strong>Résumé percutant et détaillé de l'événement.</strong></p>).
    - POINTS CLÉS ("L'ESSENTIEL") : Juste après le chapô, insère une liste à puces de 4 points précis : <ul style="font-size: 18px; line-height: 1.6;"><li>Point 1</li><li>Point 2</li><li>Point 3</li><li>Point 4</li></ul>.
    - STRUCTURE & SECONDE IMAGE : Utilise au moins DEUX sous-titres <h2>. Place le marqueur textuel exact [IMAGE_2] juste après le premier sous-titre <h2>.
    - ENCADRÉ PRATIQUE LOCAL : Insère un encadré stylisé : <div style="background: #f4f6f8; border-left: 4px solid #0073aa; padding: 15px; margin: 20px 0; font-size: 18px;"><strong>Point pratique / Météo & Circulation en Ariège :</strong> [Détails pratiques]</div>.
    - TAILLE DE TEXTE : Tous les paragraphes du corps de texte doivent utiliser la balise <p style="font-size: 18px; line-height: 1.6;">.
    - DONNÉES STRUCTURÉES (SCHEMA.ORG) : À la toute fin du HTML, ajoute un bloc JSON-LD valide : <script type="application/ld+json">{{"@context": "[https://schema.org](https://schema.org)", "@type": "NewsArticle", "headline": "TITRE_ARTICLE", "description": "META_DESCRIPTION"}}</script>.
    - LONGUEUR : Impérativement entre 500 et 800 mots (développe le contexte, les enjeux locaux, les impacts concrets et les perspectives sans répéter inutilement).

    {linking_instructions}

    - Réponds UNIQUEMENT sous forme d'un objet JSON strict contenant exactement ces clés :
      "titre_seo": "Titre percutant de 45 caractères max",
      "slug_url": "url-courte",
      "meta_description": "Extrait SEO de 145 à 155 caractères",
      "mots_cles_seo": ["Ariège", "Actualité locale", "Sujet principal"],
      "contenu_html": "Corps en HTML intégrant chapô, liste à puces, h2, balise [IMAGE_2], paragraphes 18px, encadré pratique, blockquote et script ld+json",
      "mot_cle_photo": "2 mots-clés en anglais",
      "mot_cle_photo_2": "2 mots-clés en anglais",
      "nom_categorie": "Choisis obligatoirement parmi : Midi pyrénées, Faits divers, Société, Monde, Medias"
    """

    models_to_try = (
        [CACHED_OPENROUTER_MODEL] + [m for m in OPENROUTER_FREE_MODELS if m != CACHED_OPENROUTER_MODEL]
        if CACHED_OPENROUTER_MODEL
        else list(OPENROUTER_FREE_MODELS)
    )

    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "HTTP-Referer": site_url,
        "X-Title": "Actu TV 09",
        "Content-Type": "application/json",
    }

    last_error = ""
    last_text = ""

    for model_name in models_to_try:
        payload = {
            "model": model_name,
            "messages": [
                {
                    "role": "system",
                    "content": "Tu réponds exclusivement en JSON valide, sans texte hors du JSON."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "temperature": 0.6
        }

        try:
            response = requests.post(
                "[https://openrouter.ai/api/v1/chat/completions](https://openrouter.ai/api/v1/chat/completions)",
                headers=headers,
                json=payload,
                timeout=60
            )
        except Exception as e:
            last_error = f"Réseau sur {model_name}: {e}"
            continue

        last_text = response.text[:300]

        if response.status_code == 200:
            data = response.json()
            try:
                content_str = data["choices"][0]["message"]["content"]
            except Exception as e:
                raise RuntimeError(f"Structure de réponse OpenRouter inattendue : {str(data)[:300]}") from e

            if CACHED_OPENROUTER_MODEL != model_name:
                CACHED_OPENROUTER_MODEL = model_name
                print(f"    [Modèle OpenRouter actif] : {model_name}")

            return parse_json_safely(content_str)

        if response.status_code in (400, 404, 408, 429, 500, 502, 503):
            last_error = f"HTTP {response.status_code} sur {model_name}"
            if CACHED_OPENROUTER_MODEL == model_name:
                CACHED_OPENROUTER_MODEL = None
            time.sleep(2)
            continue

        raise RuntimeError(f"OpenRouter HTTP {response.status_code} ({model_name}) : {last_text}")

    raise RuntimeError(f"Aucun modèle OpenRouter disponible. Dernière erreur : {last_error} | {last_text}")


def upload_unsplash_image(keyword, alt_description):
    search_url = "[https://api.unsplash.com/search/photos](https://api.unsplash.com/search/photos)"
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
        img_url = "[https://images.unsplash.com/photo-1506744038136-46273834b3fb](https://images.unsplash.com/photo-1506744038136-46273834b3fb)"
        photographer = "Unsplash"
        photographer_url = "[https://unsplash.com](https://unsplash.com)"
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
    existing_text = " ".join(existing_titles)
    recent_posts = get_recent_posts_for_internal_linking()
    published_per_category = defaultdict(int)
    articles_created = 0

    for rss_url in RSS_SOURCES:
        if all(published_per_category[cat] >= MAX_ARTICLES_PER_CATEGORY for cat in ALLOWED_CATEGORIES):
            print("    [Info] Quotas atteints pour toutes les catégories. Arrêt anticipé.")
            break

        print(f"Lecture du flux : {rss_url}")
        try:
            resp = requests.get(rss_url, headers=HEADERS_RSS, timeout=15)
            feed = feedparser.parse(resp.content)
        except Exception as e:
            print(f"Erreur flux : {e}")
            continue

        sorted_entries = sort_entries_by_recency(feed.entries)

        for entry in sorted_entries[:ENTRIES_PER_FEED]:
            if all(published_per_category[cat] >= MAX_ARTICLES_PER_CATEGORY for cat in ALLOWED_CATEGORIES):
                break

            clean_title = clean_source_title(entry.title)
            significant_words = [w for w in clean_title.lower().split() if len(w) >= 5 and w != "ariège"]
            if significant_words and all(w in existing_text for w in significant_words[:3]):
                print(f"    [Ignoré - déjà publié] {clean_title}")
                continue

            summary_raw = entry.get("summary", entry.get("description", clean_title))
            clean_summary = BeautifulSoup(summary_raw, "html.parser").get_text().strip() or clean_title

            print(f"    [Rédaction] {clean_title}")
            try:
                article = rewrite_article_seo(clean_title, clean_summary, WP_URL, recent_posts)
                category_name = normalize_category(article.get("nom_categorie", "Midi pyrénées"))

                if published_per_category[category_name] >= MAX_ARTICLES_PER_CATEGORY:
                    print(f"    [Ignoré - quota {MAX_ARTICLES_PER_CATEGORY} atteint pour '{category_name}']")
                    continue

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
                    img_tag_html = (
                        f'<figure style="margin: 25px 0;">'
                        f'<img src="{image_url_2}" alt="{titre_final}" style="width: 100%; border-radius: 8px;" />'
                        f'<figcaption style="font-size: 14px; text-align: center; color: #666; margin-top: 5px;">Illustration thématique - Actu TV 09</figcaption>'
                        f'</figure>'
                    )
                    content_html = content_html.replace("[IMAGE_2]", img_tag_html)

                local_hub_block = build_local_tags_block(content_html, WP_URL, category_name, tags_list)
                content_html = append_block_before_schema(content_html, local_hub_block)

                focus_keyword = tags_list[0] if tags_list else "Ariège"

                post_data = {
                    "title": titre_final,
                    "slug": article.get("slug_url", "actu-ariege"),
                    "excerpt": article.get("meta_description", ""),
                    "content": content_html,
                    "status": "draft",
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
                    existing_text += " " + titre_final.lower()
                    if "link" in created_post:
                        recent_posts = [{"title": titre_final, "link": created_post["link"]}] + recent_posts[:4]
                    print(f"    [BROUILLON CRÉÉ #{articles_created} | {category_name}] {titre_final}")

                    time.sleep(5)
                    break
                else:
                    
