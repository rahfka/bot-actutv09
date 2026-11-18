import os
import json
import time
import feedparser
import requests
from bs4 import BeautifulSoup
from google import genai

WP_URL = os.environ["WP_URL"].rstrip("/")
WP_USER = os.environ["WP_USER"]
WP_APP_PASS = os.environ["WP_APP_PASS"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
UNSPLASH_ACCESS_KEY = os.environ["UNSPLASH_ACCESS_KEY"]

client = genai.Client(api_key=GEMINI_API_KEY)
HEADERS_WP = {"User-Agent": "AriegeActuBot/1.0"}
HEADERS_RSS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

RSS_SOURCES = [
    "https://news.google.com/rss/search?q=Ari%C3%A8ge+when:24h&hl=fr&gl=FR&ceid=FR:fr"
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

def rewrite_article_seo(title, summary):
    prompt = f"""
    Tu es journaliste local en Ariège (09). À partir de cette information :
    Titre : {title}
    Résumé : {summary}

    Rédige un article d'actualité original, factuel, sans aucun plagiat.
    Contraintes :
    - Ton journalistique local neutre et fluide.
    - HTML propre uniquement avec <p>, <h2> et <ul><li> (sans <h1>, sans style CSS fixe).
    - Longueur : 350 à 450 mots.
    - Réponds UNIQUEMENT en JSON strict avec ces clés :
      "titre_seo": "Titre accrocheur de 60 caractères max",
      "contenu_html": "Corps de l'article en HTML",
      "mot_cle_photo": "2 mots-clés simples en anglais pour Unsplash (ex: pyrenees mountains, french village)"
    """
    
    # On teste plusieurs modèles de secours si l'un est saturé
    models_to_try = ["gemini-1.5-flash", "gemini-2.5-flash"]
    
    for model_name in models_to_try:
        for attempt in range(2):
            try:
                print(f"    [IA] Tentative avec {model_name} (essai {attempt+1})...")
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config={"response_mime_type": "application/json"}
                )
                return json.loads(response.text)
            except Exception as e:
                print(f"    [Alerte {model_name}] Échec : {e}. Nouvelle tentative dans 5s...")
                time.sleep(5)
                
    raise Exception("Tous les modèles Gemini sont saturés pour le moment.")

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
            if significant_words and all(w in existing_text for w in significant_words[:3]):
                print(f"    [Ignoré - déjà publié] {entry.title}")
                continue

            summary_raw = entry.get("summary", entry.get("description", entry.title))
            clean_summary = BeautifulSoup(summary_raw, "html.parser").get_text().strip()
            if not clean_summary:
                clean_summary = entry.title

            print(f"    [Rédaction en cours] {entry.title}")
            try:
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
                    print(f"    [SUCCÈS] Brouillon créé : {article['titre_seo']}")
                else:
                    print(f"    [ERREUR WP {res.status_code}] : {res.text}")
            except Exception as e:
                print(f"    [ERREUR TRAITEMENT] : {e}")

            if articles_created >= 2:
                return

if __name__ == "__main__":
    run()
