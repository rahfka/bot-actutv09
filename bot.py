import os
import json
import feedparser
import requests
from bs4 import BeautifulSoup
from openai import OpenAI

WP_URL = os.environ["WP_URL"].rstrip("/")
WP_USER = os.environ["WP_USER"]
WP_APP_PASS = os.environ["WP_APP_PASS"]
OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
UNSPLASH_ACCESS_KEY = os.environ["UNSPLASH_ACCESS_KEY"]

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)

HEADERS_WP = {"User-Agent": "AriegeActuBot/1.0"}
HEADERS_RSS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

RSS_SOURCES = [
    "https://news.google.com/rss/search?q=Ari%C3%A8ge+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Foix+ari%C3%A8ge+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Pamiers+ari%C3%A8ge+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Saint-Girons+ari%C3%A8ge+when:24h&hl=fr&gl=FR&ceid=FR:fr"
]

def get_already_published_titles():
    res = requests.get(
        f"{WP_URL}/wp-json/wp/v2/posts?per_page=50&status=any",
        auth=(WP_USER, WP_APP_PASS),
        headers=HEADERS_WP
    )
    print(f"Connexion WordPress : {res.status_code}")
    if res.status_code == 200:
        return [post["title"]["rendered"].lower() for post in res.json()]
    return []

def get_or_create_category(category_name):
    res = requests.get(
        f"{WP_URL}/wp-json/wp/v2/categories",
        params={"search": category_name},
        auth=(WP_USER, WP_APP_PASS),
        headers=HEADERS_WP
    )
    if res.status_code == 200:
        cats = res.json()
        for cat in cats:
            if cat["name"].lower() == category_name.lower():
                return cat["id"]
                
    create_res = requests.post(
        f"{WP_URL}/wp-json/wp/v2/categories",
        json={"name": category_name},
        auth=(WP_USER, WP_APP_PASS),
        headers=HEADERS_WP
    )
    if create_res.status_code == 201:
        create_res.json()["id"]
    return None

def rewrite_article_seo(title, summary, site_url):
    prompt = f"""
    Tu es journaliste local en Ariège (09). À partir de cette information :
    Titre : {title}
    Résumé : {summary}

    Rédige un article d'actualité original, factuel, sans aucun plagiat.
    Contraintes SEO strictes :
    - Ton journalistique local neutre et fluide.
    - HTML propre uniquement avec <p>, <h2> et <ul><li> (sans <h1>, sans style CSS fixe).
    - Longueur : 350 à 450 mots.
    - IMPORTANT : Dans le corps du texte (<p>), intègre obligatoirement un lien hypertexte contextuel vers le site d'actualité locale (par exemple en faisant référence aux autres actualités du département sur <a href="{site_url}">Actu TV 09</a>) pour assurer le maillage interne.
    - Réponds UNIQUEMENT sous forme d'un objet JSON strict valide contenant exactement ces clés :
      "titre_seo": "Titre percutant de 50 caractères maximum",
      "slug_url": "url-courte-de-l-article-en-cinq-mots-max",
      "contenu_html": "Corps de l'article en HTML avec le lien inclus",
      "mot_cle_photo": "2 mots-clés simples en anglais pour Unsplash",
      "nom_categorie": "Catégorie courte et pertinente (ex: Faits divers, Politique, Économie, Culture, Sports, Environnement ou Vie locale)"
    """
    
    response = client.chat.completions.create(
        model="openai/gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"}
    )
    return json.loads(response.choices[0].message.content)

def upload_unsplash_image(keyword, alt_description):
    search_url = "https://api.unsplash.com/search/photos"
    params = {
        "query": keyword,
        "per_page": 1,
        "orientation": "landscape",
        "client_id": UNSPLASH_ACCESS_KEY
    }
    res = requests.get(search_url, params=params).json()
    if not res.get("results"):
        return None

    photo = res["results"][0]
    img_url = photo["urls"]["regular"]
    photographer = photo["user"]["name"]
    photographer_url = photo["user"]["links"]["html"]

    requests.get(photo["links"]["download_location"], params={"client_id": UNSPLASH_ACCESS_KEY})

    img_data = requests.get(img_url).content
    wp_media_headers = {
        **HEADERS_WP,
        "Content-Disposition": "attachment; filename=actu-ariege.jpg",
        "Content-Type": "image/jpeg"
    }
    media_res = requests.post(
        f"{WP_URL}/wp-json/wp/v2/media",
        headers=wp_media_headers,
        data=img_data,
        auth=(WP_USER, WP_APP_PASS)
    )

    if media_res.status_code == 201:
        media_id = media_res.json()["id"]
        caption = f'Photo : <a href="{photographer_url}?utm_source=ariege_actu&utm_medium=referral" target="_blank" rel="noopener">{photographer}</a> / Unsplash'
        requests.post(
            f"{WP_URL}/wp-json/wp/v2/media/{media_id}",
            json={"alt_text": alt_description, "caption": caption},
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP
        )
        return media_id
    return None

def run():
    existing_titles = get_already_published_titles()
    existing_text = " ".join(existing_titles)
    articles_created = 0

    for rss_url in RSS_SOURCES:
        print(f"Lecture du flux : {rss_url}")
        try:
            resp = requests.get(rss_url, headers=HEADERS_RSS, timeout=10)
            feed = feedparser.parse(resp.content)
        except Exception as e:
            print(f"Erreur lecture flux : {e}")
            continue

        print(f" -> {len(feed.entries)} articles trouvés")

        for entry in feed.entries[:2]:
            significant_words = [w for w in entry.title.lower().split() if len(w) >= 5 and w != "ariège"]
            if significant_words and all(w in existing_text for w in significant
