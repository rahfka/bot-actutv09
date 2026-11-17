import os
import requests

# Récupération des secrets WordPress
WP_USER = os.environ.get("WP_USER")
WP_APP_PASSWORD = os.environ.get("WP_APP_PASSWORD")
WP_URL = 'https://actutv09.fr'

print("--- Test de connexion WordPress ---")

if not WP_USER or not WP_APP_PASSWORD:
    print("Erreur : Les secrets WordPress ne sont pas détectés.")
    exit(1)

# Test de lecture de l'API WordPress (récupération des 1 derniers articles)
try:
    response = requests.get(f"{WP_URL}/wp-json/wp/v2/posts?per_page=1", auth=(WP_USER, WP_APP_PASSWORD))
    
    if response.status_code == 200:
        print("SUCCÈS : Connexion établie avec WordPress ! L'API fonctionne.")
        posts = response.json()
        if posts:
            print(dernier article trouvé sur le site : "{posts[0]['title']['rendered']}")
        else:
            print("Le site est connecté, mais aucun article n'a encore été publié.")
    else:
        print(f"ERREUR : WordPress a refusé la connexion (Code {response.status_code})")
        print(response.text)

except Exception as e:
    print(f"ERREUR TECHNIQUE : {e}")
