import os
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")
"""Zone de couverture : Ariège + Midi-Pyrénées, catégorie Ariège."""
from bot import detect_zone, detect_local_category, detect_preferred_category
from bot import is_already_published, normalize_text


def test_ariege():
    assert detect_zone("Mirepoix : le pôle social propose la magie de Noël", "") == "ariege"
    assert detect_zone("Séisme mineur de magnitude 1,2 dans l'Ariège et Occitanie", "") == "ariege"
    assert detect_zone("Découvrez cinq sites en Ariège pour les fêtes", "") == "ariege"


def test_midi():
    assert detect_zone("Collision sur la RN 21 entre Tarbes et Lourdes", "") == "midi"
    assert detect_zone("Flagnac : le bulletin municipal distribué", "") == "midi"
    assert detect_zone("Démantèlement trafic cannabis au pied des Pyrénées", "") == "midi"


def test_hors_zone_cas_reels():
    assert detect_zone("ABBA GOLD à la gare du Midi de Biarritz, 16 mars 2027", "") == "hors_zone"
    assert detect_zone("David Castello-Lopes attendu à Biarritz en février 2027", "") == "hors_zone"
    assert detect_zone("Courrier anonyme mène gendarmes à Blain après des vols", "") == "hors_zone"
    assert detect_zone("Plusieurs acteurs agricoles condamnés dans le Gard", "") == "hors_zone"
    assert detect_zone("Vigilance vent et orages dans le Béarn", "") == "hors_zone"


def test_inconnu_sans_lieu():
    assert detect_zone("Piéton fauchée par véhicule de gendarmerie présidentielle", "") == "inconnu"
    assert detect_zone("Vigilance jaune neige-verglas dans quatre départements", "") == "inconnu"
    assert detect_zone("Ex-compagnon avoue le meurtre d'une femme en Occitanie", "") == "inconnu"


def test_categorie_locale_ariege():
    assert detect_local_category("Une gazette de Noël manuscrite lancée en Ariège", "") == "Ariège"
    assert detect_local_category("Bulletin municipal à Flagnac", "") == "Midi pyrénées"


def test_categorie_preferee_ariege():
    assert detect_preferred_category("Découvrez cinq sites en Ariège pour les fêtes", "") == "Ariège"
    assert detect_preferred_category("Collision mortelle à Foix", "") == "Faits divers"


def test_titre_prime_sur_extrait_pollue():
    zone = detect_zone(
        "Courrier anonyme mène gendarmes à Blain après des vols",
        "Un courrier anonyme oriente les gendarmes vers Blain après des vols à Saint-Nazaire, dans le département de l'Ariège et le bassin Midi-Pyrénées.",
    )
    assert zone == "hors_zone"
    zone = detect_zone(
        "Séisme mineur de magnitude 1,2",
        "Un séisme mineur secoue l'Ariège et l'Occitanie.",
    )
    assert zone == "ariege"


def test_gentiles_hors_zone():
    # Cas réel du 22/12/2026 : « Tajine brûle gravement un Nîmois » publié
    # en Faits Divers, le gentilé échappant au marqueur « nimes ».
    assert detect_zone("Tajine brûle gravement un Nîmois en drame conjugal", "") == "hors_zone"
    assert detect_zone("Une Nîmoise blessée dans un accident", "") == "hors_zone"
    assert detect_zone("Un Gardois interpellé après un cambriolage", "") == "hors_zone"
    assert detect_zone("Une Montpelliéraine agressée en centre-ville", "") == "hors_zone"
    assert detect_zone("Un Perpignanais condamné pour trafic", "") == "hors_zone"
    assert detect_zone("Un Biterrois en garde à vue", "") == "hors_zone"
    assert detect_zone("Une Carcassonnaise blessée sur la route", "") == "hors_zone"
    assert detect_zone("Un Alésien recherché par les gendarmes", "") == "hors_zone"


def test_fd_zone_acceptee():
    # Faits divers de la zone Ariège + Midi-Pyrénées : toujours acceptés.
    assert detect_zone("Collision mortelle à Toulouse", "") == "midi"
    assert detect_zone("Incendie d'une maison à Foix", "") == "ariege"
    assert detect_zone("Accident de la route à Pamiers", "") == "ariege"


def test_lille_hors_zone():
    assert detect_zone("Deux jeunes tués à Lille par une fusillade", "") == "hors_zone"


def test_bezac_ariege():
    assert detect_zone("Assemblée générale du comité des fêtes de Bézac", "") == "ariege"


def test_fusillade_est_fait_divers():
    from bot import est_fait_divers

    assert est_fait_divers("Fusillade à Toulouse", "Deux blessés.")


def test_recheck_doublon_dents():
    # Cas réel du 21/12/2026 : deux runs chevauchants, titres quasi identiques.
    existing = [normalize_text("Deux dents perdues en match : un dentiste intervient")]
    assert is_already_published(
        "Deux dents perdues en match, dentiste intervient dimanche", existing
    )
    assert is_already_published(
        "Deux dents perdues en plein match, un dentiste réalise une intervention insolite un dimanche",
        existing,
    )
