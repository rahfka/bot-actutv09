import os
import feedparser
import requests
from google import genai

# Récupération des secrets configurés dans GitHub Actions
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
WP_USER = os.environ.get("WP_USER")
WP_APP_PASSWORD = os.environ.get("WP_APP_PASSWORD")

WP_URL = 'https://actutv09.fr'
RSS_URL = 'https://www.ladepeche.fr/rss.xml'

if not GEMINI_API_KEY or not WP_USER or not WP_APP_PASSWORD:
    print("Erreur : Secrets manquants.")
    exit(1)

# Initialisation du client Gemini
client = genai.Client(api_key=GEMINI_API_KEY)

# Lecture du flux RSS
feed = feedparser.parse(RSS_URL)

if not feed.entries:
    print("Erreur : Impossible de lire le flux RSS.")
    exit(1)

print("--- Lancement du bot ---")
entry = feed.entries[0]
title = entry.title
description = entry.get('summary', '')

print(f"Article trouvé : {title}")

# Génération du contenu via l'API Gemini
prompt = (
    "Agis comme un journaliste local pour l'Ariège (actutv09.fr). "
    "Réécris cet article en français, ton professionnel, format HTML (balises <h2> et <p>), minimum 300 mots. "
    f"Voici l'article : {description}"
)

response = client.models.generate_content(
    model='gemini-2.5-flash',
    contents=prompt,
)
content = response.text

# Publication automatique sur WordPress via l'API REST
wp_auth = (WP_USER, WP_APP_PASSWORD)
post_data = {
    'title': title,
    'content': content,
    'status': 'publish'
}

wp_response = requests.post(f"{WP_URL}/wp-json/wp/v2/posts", json=post_data, auth=wp_auth)

if wp_response.status_code == 201:
    print("SUCCÈS : Article publié sur WordPress !")
else:
    print(f"Erreur WordPress : {wp_response.text}")
