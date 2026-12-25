"""Le bloc « À lire aussi » doit être au milieu de l'article."""
import os
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

from bot import insert_block_middle, ensure_seo_structure_and_keyword

BLOCK = '<blockquote><em>À lire aussi : <a href="https://x">Titre</a></em></blockquote>'


_TEXTES = [
    "Les secours sont intervenus tôt ce matin dans le village ariégeois concerné par l'alerte.",
    "Les habitants du quartier racontent une nuit agitée, entre sirènes et circulation déviée.",
    "La mairie confirme que les services techniques restent mobilisés sur le terrain toute la journée.",
    "Les gendarmes poursuivent leurs vérifications pour établir précisément le déroulement des faits.",
    "Une cellule d'information a été ouverte pour répondre aux questions des familles du secteur.",
    "La situation devrait revenir progressivement à la normale dans les prochaines heures selon la préfecture.",
]


def _article(n=6):
    return "\n".join(f"<p>{_TEXTES[i]}</p>" for i in range(n))


def test_insertion_au_milieu():
    out = insert_block_middle(_article(6), BLOCK)
    avant, apres = out.split(BLOCK)
    assert avant.count("</p>") >= 2
    assert apres.count("</p>") >= 1  # jamais après le dernier paragraphe


def test_court_ajoute_a_la_fin():
    out = insert_block_middle("<p>Un.</p><p>Deux.</p>", BLOCK)
    assert out.endswith(BLOCK)


def test_bloc_existant_deplace_au_milieu():
    content = _article(6) + "\n" + BLOCK
    out = ensure_seo_structure_and_keyword(content, "", "", "https://www.actutv09.fr", [])
    assert out.count("À lire aussi") == 1
    assert not out.rstrip().endswith(BLOCK)
    avant, apres = out.split("À lire aussi")
    assert avant.count("</p>") >= 2 and apres.count("</p>") >= 1


def test_bloc_cree_au_milieu_sans_bloc_existant():
    out = ensure_seo_structure_and_keyword(_article(6), "", "", "https://www.actutv09.fr", [])
    assert "À lire aussi" in out
    assert not out.rstrip().endswith("</blockquote>")
