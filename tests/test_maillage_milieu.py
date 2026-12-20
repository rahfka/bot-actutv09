"""Le bloc « À lire aussi » doit être au milieu de l'article."""
import os
os.environ.setdefault("WP_URL", "https://example.invalid")
os.environ.setdefault("WP_USER", "test")
os.environ.setdefault("WP_APP_PASS", "test")

from bot import insert_block_middle, ensure_seo_structure_and_keyword

BLOCK = '<blockquote><em>À lire aussi : <a href="https://x">Titre</a></em></blockquote>'


def _article(n=6):
    return "\n".join(f"<p>Paragraphe {i} du corps de l'article, assez long pour compter.</p>" for i in range(1, n + 1))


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
