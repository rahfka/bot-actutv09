import os
import json
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai

# Variables récupérées depuis les GitHub Secrets
WP_URL = os.environ["WP_URL"].rstrip("/")
WP_USER = os.environ["WP_USER"]
WP_APP_PASS = os.environ["WP_APP_PASS"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
UNSPLASH_ACCESS_KEY = os.environ["UNSPLASH_ACCESS_KEY"]

client = genai.Client(api_key=GEMINI_API_KEY)
HEADERS_WP = {"User-Agent": "AriegeActuBot/1.0"}

# Liste des flux RSS locaux surveillés en Ariège
RSS_SOURCES = [
    "https://news.google.com/rss/search?q=Ari%C3%A8ge+when:12h&hl=fr&gl=FR&ceid=FR:fr",
    "https://france3-regions.franceinfo.fr/occitanie/ariege/rss.xml",
    "https://actu.fr/occitanie/ariege_09/rss.xml"
]

def get_already_published_titles():
    res = requests.get(
        f"{WP_URL}/wp-json/wp/v2/posts?per_page=50&status=any",
        auth=(WP_USER, WP_APP_PASS),
        headers=HEADERS_WP
    )
    if res.status_code == 200:
        return [post["title"]["rendered"].lower() for post in res.json()]
    return []

def rewrite_article_seo(title, summary):
    prompt = f"""
    Tu es journaliste local en Ariège (09). À partir de cette information :
    Titre : {title}
    Résumé : {summary}

    Rédige un article d'actualité original, factuel, sans aucun plagiat.
    Contraintes :
    - Ton journalistique local neutre et fluide.
    - HTML propre uniquement avec <p>, <h2> et <ul><li> (sans <h1>, sans style CSS fixe pour un affichage parfait sur mobile, tablette et ordinateur).
    - Longueur : 350 à 450 mots.
    - Réponds UNIQUEMENT en JSON strict avec ces clés :
      "titre_seo": "Titre accrocheur de 60 caractères max",
      "contenu_html": "Corps de l'article en HTML",
      "mot_cle_photo": "2 mots-clés simples en anglais pour Unsplash (ex: pyrenees mountains, french village)"
    """
    response = client.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
        config={"response_mime_type": "application/json"}
    )
    return json.loads(response.text)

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
    articles_created = 0

    # Parcourt chaque source RSS
    for rss_url in RSS_SOURCES:
        feed = feedparser.parse(rss_url)
        for entry in feed.entries[:2]: # Prend les 2 plus récents de chaque source
            if any(word in " ".join(existing_titles) for word in entry.title.lower().split()[:4]):
                continue

            summary_raw = entry.get("summary", entry.get("description", ""))
            clean_summary = BeautifulSoup(summary_raw, "html.parser").get_text()
            
            if len(clean_summary) < 20:
                continue # Ignore si le résumé est trop vide

            article = rewrite_article_seo(entry.title, clean_summary)
            media_id = upload_unsplash_image(article["mot_cle_photo"], article["titre_seo"])

            post_data = {
                "title": article["titre_seo"],
                "content": article["contenu_html"],
                "status": "draft",
                "featured_media": media_id
            }

            res = requests.post(
                f"{WP_URL}/wp-json/wp/v2/posts",
                json=post_data,
                auth=(WP_USER, WP_APP_PASS),
                headers=HEADERS_WP
            )
            
            if res.status_code == 201:
                articles_created += 1
                print(f"Brouillon créé : {article['titre_seo']}")
                
            if articles_created >= 3:
                return # Limite à 3 articles par heure max pour ne pas saturer le site

if __name__ == "__main__":
    run()
