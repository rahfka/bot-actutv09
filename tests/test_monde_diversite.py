"""La catégorie Monde ne doit pas être monopolisée par un seul sujet."""
import os
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

from bot import _world_topic, _world_diversity_penalty

RECENTS = [
    "Poutine défend sa guerre G20, Zelensky absent Bruxelles",
    "Entrée de l'Ukraine: fin de l'agriculture française",
    "Russie prépare une attaque possible contre l'Otan",
    "Espagne : le parquet européen perquisitionne Vox à Madrid",
]


def test_sujets_detectes():
    assert _world_topic("OTAN interception missiles russes depuis l'Ukraine") == "ukraine"
    assert _world_topic("Israël déploie une Force internationale à Gaza") == "proche-orient"
    assert _world_topic("Séisme de magnitude 6 au Japon") == "asie"
    assert _world_topic("Festival de cinéma : les palmarès") is None


def test_penalite_sujet_dominant():
    assert _world_diversity_penalty("Moscou multiplie les attaques en Europe", "", RECENTS) == 6


def test_pas_de_penalite_autre_sujet():
    assert _world_diversity_penalty("Trump annonce de nouveaux droits de douane", "", RECENTS) == 0
    assert _world_diversity_penalty("Séisme au Japon, alerte tsunami levée", "", RECENTS) == 0


def test_pas_de_penalite_sujet_peu_present():
    assert _world_diversity_penalty("Nouvelle loi en Espagne", "", RECENTS) == 0
