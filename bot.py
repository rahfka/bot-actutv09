import os
import time
import feedparser
import requests
from google import genai

# ==========================================
# CONFIGURATION VIA LES SECRETS GITHUB
# ==========================================
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
WP_USER = os.environ.get("WP_USER")
WP_APP_PASSWORD = os.environ.get("WP_APP_PASSWORD")

WP_URL = 'https://actutv09.fr'
RSS_URL = 'https://www.ladepeche.fr/rss.xml'
HISTORY_FILE = 'processed_urls.txt'

# Vérification des clés
if not GEMINI_API_KEY or not WP_USER or not WP_APP_PASSWORD:
    print("Erreur: Les secrets GitHub (GEMINI_API_KEY, WP_USER, WP_APP_PASSWORD) ne sont pas définis.")
    exit(1)

# Initialisation du client Gemini
client = genai.Client(api_key=GEMINI_API_KEY)

def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
            return set(line.strip() for line in f if line.strip())
    return set()

def save_to_history(link):
    with open(HISTORY_FILE, 'a', encoding='utf-8') as f:
        f.write(link + '\n')

print("--- Démarrage du bot Actutv09 (Python + Gemini + Secrets) ---")

processed_links = load_history()
feed = feedparser.parse(RSS_URL)

if not feed.entries:
    print("Erreur: Impossible de lire le flux RSS.")
    exit()

articles_published = 0
max_articles = 2  # Nombre max par exécution pour éviter les timeouts

for entry in feed.entries:
    if articles_published >= max_articles:
        break

    title = entry.title
    link = entry.link
    description = entry.get('summary', '')

    if link in processed_links:
        continue

    print(f"\nExamen : {title}")

    # Prompt pour Gemini
    prompt = (
        "Agis comme un journaliste local pour un site d'actualité axé sur l'Ariège (actutv09.fr). "
        "Réécris l'article suivant en français, avec un ton journalistique neutre et professionnel. "
        "Fais au minimum 350 mots. Structure le texte en utilisant des balises HTML <h2> pour les sous-titres et <p> pour les paragraphes. "
        "Ne copie aucune phrase de l'original. "
        "Si l'article ne concerne absolument pas l'Ariège ou ses environs proches (Foix, Pamiers, Saint-Girons, Lavelanet, etc.), réponds uniquement par 'IGNORE'. "
        f"Voici l'article source : {description}"
    )

    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        rewritten_content = response.text
    except Exception as e:
        print(f"-> Erreur API Gemini : {e}")
        continue

    if not rewritten_content or 'IGNORE' in rewritten_content.upper():
        print("-> Ignoré par l'IA (hors sujet Ariège ou filtré).")
        save_to_history(link)
        continue

    print("-> Article réécrit avec succès par Gemini.")

    # Publication sur WordPress
    wp_auth = (WP_USER, WP_APP_PASSWORD)
    post_data = {
        'title': title,
        'content': rewritten_content,
        'status': 'publish',  # Mettre 'draft' si vous voulez valider avant publication
        'categories': [1]     # ID de votre catégorie WordPress
    }

    wp_response = requests.post(f"{WP_URL}/wp-json/wp/v2/posts", json=post_data, auth=wp_auth)
    
    if wp_response.status_code == 201:
        post_id = wp_response.json().get('id')
        print(f"-> SUCCESS : Article publié sur WordPress (ID: {post_id})")
        articles_published += 1
        save_to_history(link)
    else:
        print(f"-> Erreur WordPress : {wp_response.text}")

    time.sleep(2)

print(f"\n--- Fin de l'exécution. Articles publiés : {articles_published} ---")
