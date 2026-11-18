import os
import json
import feedparser
import requests
from bs4 import BeautifulSoup

WP_URL = os.environ["WP_URL"].rstrip("/")
WP_USER = os.environ["WP_USER"]
WP_APP_PASS = os.environ["WP_APP_PASS"]
OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
UNSPLASH_ACCESS_KEY = os.environ["UNSPLASH_ACCESS_KEY"]

HEADERS_WP = {"User-Agent": "AriegeActuBot/1.0"}
HEADERS_RSS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# Sources RSS sécurisées et ciblées sur l'Ariège, ses villes et ses thématiques
RSS_SOURCES = [
    "https://news.google.com/rss/search?q=Ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Foix+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Pamiers+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Saint-Girons+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Lavelanet+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Tarascon-sur-Ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Mazeres+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=Ax-les-Thermes+ariege+when:24h&hl=fr&gl=FR&ceid=FR:fr",
    "https://news.google.com/rss/search?q=tourisme+ariege+pyrenees+when:24h&hl=fr&gl=FR&ceid=FR:fr"
]

def clean_source_title(raw_title):
    """Supprime le nom du média source après le dernier tiret ou barre verticale."""
    for separator in [" - ", " | ", " – "]:
        if separator in raw_title:
            raw_title = raw_title.rsplit(separator, 1)[0]
    return raw_title.strip()

def get_already_published_titles():
    res = requests.get(
        f"{WP_URL}/wp-json/wp/v2/posts?per_page=50&status=any",
        auth=(WP_USER, WP_APP_PASS),
        headers=HEADERS_WP
    )
    if res.status_code == 200:
        return [post["title"]["rendered"].lower() for post in res.json()]
    return []

def get_recent_posts_for_internal_linking():
    """Récupère les derniers articles publiés sur le site pour faire du maillage interne."""
    try:
        res = requests.get(
            f"{WP_URL}/wp-json/wp/v2/posts?per_page=5&status=publish",
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP
        )
        if res.status_code == 200:
            posts = res.json()
            return [{"title": p["title"]["rendered"], "link": p["link"]} for p in posts]
    except Exception as e:
        print(f"    [Erreur Maillage Interne] {e}")
    return []

def get_or_create_category(category_name):
    allowed_categories = ["Midi pyrénées", "Faits divers", "Société", "Monde", "Medias"]
    if category_name not in allowed_categories:
        category_name = "Midi pyrénées"

    try:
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
            headers=HEADERS_WP
        )
        if res.status_code == 200:
            tags = res.json()
            for tag in tags:
                if tag["name"].lower() == tag_name.lower():
                    return tag["id"]
                    
        create_res = requests.post(
            f"{WP_URL}/wp-json/wp/v2/tags",
            json={"name": tag_name},
            auth=(WP_USER, WP_APP_PASS),
            headers=HEADERS_WP
        )
        if create_res.status_code == 201:
            return create_res.json()["id"]
    except Exception as e:
        print(f"    [Erreur Tag] {e}")
    return None

def rewrite_article_seo(title, summary, site_url, recent_posts):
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
    
    Règles de précision et de profondeur journalistique :
    - INTERDICTION ABSOLUE : Ne cite jamais le nom d'un autre média ou journal concurrent (pas de mention de La Dépêche, Actu.fr, Gazette, etc.).
    - RICHESSE D'INFORMATION : Fournis un maximum de précisions contextuelles. Intègre des détails géographiques précis (communes, vallées, axes routiers concernés), les enjeux socio-économiques, les réactions des acteurs locaux (élus, associations, habitants ou services de l'État), et les aspects pratiques ou historiques en lien avec le sujet.
    - CHAPÔ (INTRODUCTION) : Commence obligatoirement l'article par un paragraphe de chapô en GRAS et en taille 18px (<p style="font-size: 18px; line-height: 1.6;"><strong>Résumé percutant et détaillé de l'événement.</strong></p>).
    - POINTS CLÉS ("L'ESSENTIEL") : Juste après le chapô, insère obligatoirement une liste à puces de 4 points précis résumant les faits majeurs : <ul style="font-size: 18px; line-height: 1.6;"><li>Point 1</li><li>Point 2</li><li>Point 3</li><li>Point 4</li></ul>.
    - STRUCTURE : Utilise au moins DEUX sous-titres <h2> pertinents au fil du texte pour structurer les différentes dimensions de l'information (par exemple : un sur le contexte/les faits, et un sur les enjeux/conséquences).
    - TAILLE DE TEXTE : Tous les paragraphes du corps de texte doivent obligatoirement utiliser la balise <p style="font-size: 18px; line-height: 1.6;">.
    - APPEL À L'ENGAGEMENT : Termine par une invitation aux Ariégeois à réagir.
    - LONGUEUR : Vise un article dense et complet de **500 à 650 mots**.
    
    {linking_instructions}
    
    - Réponds UNIQUEMENT sous forme d'un objet JSON strict valide contenant exactement ces clés :
      "titre_seo": "Titre percutant de 45 caractères maximum pour respecter SureRank",
      "slug_url": "url-courte",
      "meta_description": "Extrait SEO accrocheur de 145 à 155 caractères maximum résumant l'article pour Google",
      "mots_cles_seo": ["Ariège", "Actualité locale", "Nom de la ville", "Sujet principal"],
      "contenu_html": "Corps complet et détaillé de l'article en HTML respectant toutes les consignes (chapô, liste ul à 4 points, plusieurs h2, paragraphes 18px, blockquote italique)",
      "mot_cle_photo": "2 mots-clés simples en anglais pour Unsplash",
      "nom_categorie": "Choisis obligatoirement parmi cette liste exacte : Midi pyrénées, Faits divers, Société, Monde, Medias"
    """
    
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "openai/gpt-4o-mini",
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"}
    }
    
    response = requests.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload)
    data = response.json()
    content_str = data["choices"][0]["message"]["content"]
    return json.loads(content_str)

def upload_unsplash_image(keyword, alt_description):
    search_url = "https://api.unsplash.com/search/photos"
    keywords_to_try = [keyword, "pyrenees landscape", "french countryside"]
    
    photo = None
    for kw in keywords_to_try:
        params = {
            "query": kw,
            "per_page": 1,
            "orientation": "landscape",
            "client_id": UNSPLASH_ACCESS_KEY
        }
        res = requests.get(search_url, params=params).json()
        if res.get("results"):
            photo = res["results"][0]
            break

    if not photo:
        return None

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
    
    recent_posts = get_recent_posts_for_internal_linking()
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
            clean_title = clean_source_title(entry.title)
            
            significant_words = [w for w in clean_title.lower().split() if len(w) >= 5 and w != "ariège"]
            if significant_words and all(w in existing_text for w in significant_words[:3]):
                print(f"    [Ignoré - déjà publié] {clean_title}")
                continue

            summary_raw = entry.get("summary", entry.get("description", clean_title))
            clean_summary = BeautifulSoup(summary_raw, "html.parser").get_text().strip()
            if not clean_summary:
                clean_summary = clean_title

            print(f"    [Rédaction Approfondie] {clean_title}")
            try:
                article = rewrite_article_seo(clean_title, clean_summary, WP_URL, recent_posts)
                
                cat_id = get_or_create_category(article.get("nom_categorie", "Midi pyrénées"))
                
                tag_ids = []
                tags_list = article.get("mots_cles_seo", ["Ariège", "Actualité locale"])
                if isinstance(tags_list, list):
                    for t_name in tags_list:
                        if t_name and isinstance(t_name, str):
                            t_id = get_or_create_tag(t_name.strip())
                            if t_id:
                                tag_ids.append(t_id)

                media_id = upload_unsplash_image(article["mot_cle_photo"], article["titre_seo"])

                focus_keyword = tags_list[0] if tags_list and isinstance(tags_list, list) else "Ariège"

                post_data = {
                    "title": article["titre_seo"],
                    "slug": article.get("slug_url", "actu-ariege"),
                    "excerpt": article.get("meta_description", ""),
                    "content": article["contenu_html"],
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
                    headers=HEADERS_WP
                )

                if res.status_code == 201:
                    articles_created += 1
                    print(f"    [SUCCÈS - ARTICLE APPROFONDI] Article publié : {article['titre_seo']}")
                else:
                    print(f"    [ERREUR WP {res.status_code}] : {res.text}")
            except Exception as e:
                print(f"    [ERREUR TRAITEMENT] : {e}")

            if articles_created >= 2:
                return

if __name__ == "__main__":
    run()
