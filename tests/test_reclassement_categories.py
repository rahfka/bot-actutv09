"""Reclassement rétroactif des catégories par zone géographique."""
import os
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

from bot import _categorie_cible_reclassement, detect_zone


def test_ariegeois_depuis_locale():
    assert _categorie_cible_reclassement("ariege", "Midi pyrénées") == "Ariège"
    assert _categorie_cible_reclassement("ariege", "Société") == "Ariège"
    assert _categorie_cible_reclassement("ariege", "Ariège") is None


def test_hors_zone_depuis_locale():
    assert _categorie_cible_reclassement("hors_zone", "Midi pyrénées") == "Faits divers"
    assert _categorie_cible_reclassement("hors_zone", "Ariège") == "Faits divers"


def test_midi_depuis_ariege():
    assert _categorie_cible_reclassement("midi", "Ariège") == "Midi pyrénées"
    assert _categorie_cible_reclassement("midi", "Midi pyrénées") is None


def test_rubriques_thematiques_intactes():
    assert _categorie_cible_reclassement("ariege", "Faits divers") is None
    assert _categorie_cible_reclassement("hors_zone", "Monde") is None
    assert _categorie_cible_reclassement("inconnu", "Midi pyrénées") is None


def test_cas_reels_20dec():
    zone = detect_zone("Courrier anonyme mène gendarmes à Blain après des vols", "")
    assert _categorie_cible_reclassement(zone, "Midi pyrénées") == "Faits divers"
    zone = detect_zone("Séisme mineur de magnitude 1,2 dans l'Ariège et Occitanie", "")
    assert _categorie_cible_reclassement(zone, "Midi pyrénées") == "Ariège"
    zone = detect_zone("Mirepoix : le pôle social propose la magie de Noël", "")
    assert _categorie_cible_reclassement(zone, "Faits divers") is None
