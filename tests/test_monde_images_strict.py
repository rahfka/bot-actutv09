import os, sys
os.environ.setdefault("WP_URL","https://example.invalid"); os.environ.setdefault("WP_USER","test"); os.environ.setdefault("WP_APP_PASS","test")
sys.path.insert(0, os.path.dirname(__file__))
import bot

def test_colombey_refuse_monde():
    assert not bot.monde_acceptable(
        "La maison de Colombey est classée monument historique",
        "La demeure de Colombey-les-Deux-Églises en Haute-Marne devient monument historique.")

def test_international_accepte():
    assert bot.monde_acceptable("Ukraine: nouvelle frappe russe sur Kiev", "La guerre continue.")

def test_france_sans_international_refuse():
    assert not bot.monde_acceptable("Réforme des retraites en France", "Le gouvernement français annonce un texte.")

def test_national_majeur_accepte():
    assert bot.monde_acceptable("Attentat en France: deuil national décrété", "Le pays est en deuil national.")

def test_image_generique_refusee():
    photo={"alt_description":"beautiful historic house building landscape","description":"","tags":[{"title":"architecture"}]}
    assert bot._photo_offtopic(photo,["colombey historic house"],"La maison de Colombey",local=False)

def test_image_lieu_acceptee():
    photo={"alt_description":"colombey house museum","description":"","tags":[{"title":"colombey"}]}
    assert not bot._photo_offtopic(photo,["colombey house"],"La maison de Colombey",local=False)

def test_image_un_seul_terme_refusee():
    photo={"alt_description":"firefighters truck","description":"","tags":[]}
    assert bot._photo_offtopic(photo,["firefighters rescue foix"],"Incendie à Foix",local=True)
