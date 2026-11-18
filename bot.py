import os
import json
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai

# Variables récupérées depuis les GitHub Secrets
WP_URL = os.environ["https://www.actutv09.fr"].rstrip("/")
WP_USER = os.environ["actutv09"]
WP_APP_PASS = os.environ["Uo0p EfFH f1Sw 3ep4 RUUP Jhp5"]
GEMINI_API_KEY = os.environ["AQ.Ab8RN6KaiG8FJbWeapMHnLlDZdNSSPMu21qeEJKWZ8jh_XiXOQ"]
UNSPLASH_ACCESS_KEY = os.environ["EXslQ9VNCTS6ltfj3ImMJ_-lbWs2lJKxUELvs7RiutA"]

client = genai.Client(api_key=GEMINI_API_KEY)
RSS_URL = "https://news.google.com/rss/search?q=Ari%C3%A8ge+when:12h&hl=fr&gl=FR&ceid=FR:fr"
HEADERS_WP = {"User-Agent": "AriegeActuBot/1.0"}

def get_already_published_titles():
    res = requests.get(
        f"{WP_URL}/wp-json/wp/v2/posts?per_page=30&status=any",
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
    """Recherche une photo sur Unsplash, déclenche le tracking et l'envoie sur WordPress."""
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
    img_url = photo["urls"]["regular"]  # Format idéal (1080px de large, léger et net sur mobile/PC)
    photographer = photo["user"]["name"]
    photographer_url = photo["user"]["links"]["html"]

    # 1. Déclenchement obligatoire du compteur de téléchargement Unsplash
    requests.get(photo["links"]["download_location"], params={"client_id": UNSPLASH_ACCESS_KEY})

    # 2. Téléchargement de l'image et envoi vers WordPress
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
        # 3. Ajout du texte alternatif SEO et du crédit photo dans la légende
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
    feed = feedparser.parse(RSS_URL)
    existing_titles = get_already_published_titles()

    for entry in feed.entries[:3]:
        if any(word in " ".join(existing_titles) for word in entry.title.lower().split()[:4]):
            continue

        clean_summary = BeautifulSoup(entry.summary, "html.parser").get_text()
        article = rewrite_article_seo(entry.title, clean_summary)
        media_id = upload_unsplash_image(article["mot_cle_photo"], article["titre_seo"])

        post_data = {
            "title": article["titre_seo"],
            "content": article["contenu_html"],
            "status": "draft",  # Gardez "draft" au début, passez à "publish" ensuite
            "featured_media": media_id
        }

        res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/posts",
            json=post_data,
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP
        )
        print(f"Statut {res.status_code} : {article['titre_seo']}")

if __name__ == "__main__":
    run()
