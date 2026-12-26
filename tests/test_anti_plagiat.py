"""Anti-plagiat : reformulation originale stricte + contrôle n-grammes.

Le prompt impose faits seulement, structure/angle propres, aucune suite
de plus de 6 mots reprise de la source, citations courtes attribuées
seulement. Avant publication, l'article est comparé au texte source
fourni au modèle : plus longue suite commune > 12 mots, au moins 2
suites d'au moins 10 mots, ou plus de 4 % de mots couverts par des
7-grammes partagés = blocage fail-closed après une relance unique.
"""

import json

import pytest

import bot
from bot import evaluer_similarite_source

SOURCE = (
    "Les secours ont déployé un important dispositif de recherche dans le "
    "secteur boisé situé au nord du village de Saint-Girons, après la "
    "disparition signalée mardi soir d'un randonneur de 68 ans parti seul "
    "sur le sentier des crêtes. Une quarantaine de pompiers, deux équipes "
    "cynophiles et un hélicoptère de la gendarmerie ont participé aux "
    "opérations dès l'aube, sous la coordination du préfet de l'Ariège. "
    "L'homme a finalement été retrouvé sain et sauf en début d'après-midi, "
    "à proximité d'une cabane de berger où il avait passé la nuit à "
    "l'abri du vent. Il a été transporté au centre hospitalier pour des "
    "examens de contrôle, sans blessure apparente selon les secours."
)

PHRASE_COPIEE = (
    "les secours ont déployé un important dispositif de recherche dans le "
    "secteur boisé situé au nord du village"
)


def _remplissage(n: int, prefixe: str) -> str:
    return " ".join(f"{prefixe}{i}" for i in range(n))


def test_copie_integrale_bloquee():
    metriques = evaluer_similarite_source(SOURCE, SOURCE)
    assert metriques["bloque"]
    assert metriques["plus_longue_suite"] > bot.PLAGIAT_SUITE_MAX_MOTS
    assert metriques["part_recopiee"] > 0.9


def test_reformulation_originale_passe():
    article = (
        "Retrouvé vivant après une nuit dehors : le randonneur de 68 ans "
        "porté disparu près de Saint-Girons a été localisé en début "
        "d'après-midi, non loin d'une cabane de berger. C'est là, à "
        "l'abri du vent, que l'homme avait attendu le jour après s'être "
        "égaré mardi soir sur le sentier des crêtes, où il marchait seul. "
        "Dès l'aube, les recherches mobilisaient une quarantaine de "
        "sapeurs-pompiers appuyés par des chiens et un hélicoptère, dans "
        "les bois au nord du village. Conduit à l'hôpital pour un bilan "
        "de contrôle, le sexagénaire ne présentait aucune blessure."
    )
    metriques = evaluer_similarite_source(article, SOURCE)
    assert not metriques["bloque"], metriques
    assert metriques["plus_longue_suite"] <= bot.PLAGIAT_SUITE_MAX_MOTS


def test_une_phrase_copiee_dans_un_long_article_bloque():
    article = (
        _remplissage(300, "propre")
        + " "
        + PHRASE_COPIEE
        + " "
        + _remplissage(300, "redaction")
    )
    metriques = evaluer_similarite_source(article, SOURCE)
    # La part recopiée est faible, mais la suite de 18 mots suffit.
    assert metriques["part_recopiee"] < bot.PLAGIAT_PART_MAX
    assert metriques["plus_longue_suite"] >= 18
    assert metriques["bloque"]


def test_copie_diffuse_par_morceaux_bloquee_par_la_part():
    source = " ".join(f"source{i}" for i in range(400))
    morceaux = [
        " ".join(f"source{i}" for i in range(debut, debut + 8))
        for debut in (0, 50, 100, 150, 200, 250)
    ]
    article = " ".join(
        f"{_remplissage(25, f'propre{k}_')} {morceau}"
        for k, morceau in enumerate(morceaux)
    )
    metriques = evaluer_similarite_source(article, source)
    assert metriques["plus_longue_suite"] == 8
    assert metriques["suites_longues"] == 0
    assert metriques["part_recopiee"] > bot.PLAGIAT_PART_MAX
    assert metriques["bloque"]


def test_citation_courte_entre_guillemets_exclue():
    article = (
        _remplissage(200, "propre")
        + " « nous avons retrouvé le randonneur sain et sauf ce matin », "
        "a déclaré le préfet de l'Ariège. "
        + _remplissage(200, "redaction")
    )
    source = SOURCE + (
        " Nous avons retrouvé le randonneur sain et sauf ce matin, "
        "a indiqué le préfet devant les journalistes présents sur place."
    )
    metriques = evaluer_similarite_source(article, source)
    assert not metriques["bloque"], metriques


def test_citation_trop_longue_bloquee():
    article = (
        _remplissage(200, "propre")
        + f" « {PHRASE_COPIEE} », a déclaré le préfet. "
        + _remplissage(200, "redaction")
    )
    metriques = evaluer_similarite_source(article, SOURCE)
    assert metriques["bloque"]


def test_copie_sans_accents_ni_casse_detectee():
    article = (
        _remplissage(200, "propre")
        + " LES SECOURS ONT DEPLOYE UN IMPORTANT DISPOSITIF DE RECHERCHE "
        "DANS LE SECTEUR BOISE SITUE AU NORD DU VILLAGE "
        + _remplissage(200, "redaction")
    )
    assert evaluer_similarite_source(article, SOURCE)["bloque"]


def test_source_trop_courte_controle_limite_sans_blocage():
    metriques = evaluer_similarite_source(SOURCE, "Un randonneur retrouvé.")
    assert metriques["controle_limite"]
    assert not metriques["bloque"]


def test_bloc_maillage_interne_exclu():
    article = (
        "<p><strong>Chapô propre.</strong></p>"
        "<blockquote><em>À lire aussi : "
        f"<a href='https://example.test/x'>{PHRASE_COPIEE}</a></em></blockquote>"
        f"<p>{_remplissage(200, 'propre')}</p>"
    )
    assert not evaluer_similarite_source(article, SOURCE)["bloque"]


# ------------------------------------------------------------- intégration
def _article_json(avec_copie: bool) -> str:
    copie = f"<p>{PHRASE_COPIEE} de Saint-Girons.</p>" if avec_copie else ""
    contenu = (
        f"<p><strong>Faits divers Ariège : {_remplissage(60, 'chapô')}</strong></p>"
        "<h2>L'essentiel à retenir</h2><ul><li>Point un développé ici.</li></ul>"
        f"<h2>Déroulement des faits</h2><p>{_remplissage(220, 'faits')}</p>"
        f"{copie}"
        f"<h2>Suites connues</h2><p>{_remplissage(220, 'suites')}</p>"
    )
    return json.dumps(
        {
            "titre_seo": "Randonneur retrouvé sain et sauf près de Saint-Girons",
            "slug_url": "randonneur-retrouve-saint-girons",
            "meta_description": (
                "Le randonneur porté disparu près de Saint-Girons a été "
                "retrouvé sain et sauf après une nuit dehors en Ariège."
            ),
            "mots_cles_seo": ["Faits divers Ariège", "Saint-Girons", "Ariège"],
            "contenu_html": contenu,
            "mots_cles_photo": ["mountain rescue helicopter"],
            "nom_categorie": "Faits divers",
        }
    )


def _run(monkeypatch, responses):
    calls = []

    def fake_llm(prompt):
        calls.append(prompt)
        return responses[min(len(calls) - 1, len(responses) - 1)]

    monkeypatch.setattr(bot, "call_llm_json", fake_llm)
    result = bot.rewrite_article_seo(
        "Disparition d'un randonneur à Saint-Girons",
        SOURCE,
        "https://example.test",
        [],
        forced_category="Faits divers",
    )
    return result, calls


def test_prompt_impose_originalite_stricte(monkeypatch):
    _, calls = _run(monkeypatch, [_article_json(False)])
    prompt = calls[0]
    assert "ORIGINALITÉ STRICTE (ANTI-PLAGIAT)" in prompt
    assert "plus de 6 mots consécutifs" in prompt
    assert "propre structure et ton propre angle" in prompt
    assert "citation courte, 12 mots maximum" in prompt
    assert "attribuée nommément à la personne" in prompt
    assert "contrôle automatique" in prompt


def test_copie_puis_reecriture_propre_publie(monkeypatch):
    result, calls = _run(
        monkeypatch, [_article_json(True), _article_json(False)]
    )
    assert len(calls) == 2
    assert "IMPORTANT ANTI-PLAGIAT" in calls[1]
    assert "important dispositif de recherche" in calls[1]
    assert result["titre_seo"]


def test_copie_persistante_bloquee_fail_closed(monkeypatch):
    calls = []

    def fake_llm(prompt):
        calls.append(prompt)
        return _article_json(True)

    monkeypatch.setattr(bot, "call_llm_json", fake_llm)
    with pytest.raises(ValueError, match="anti-plagiat"):
        bot.rewrite_article_seo(
            "Disparition d'un randonneur à Saint-Girons",
            SOURCE,
            "https://example.test",
            [],
            forced_category="Faits divers",
        )
    # Une seule relance, puis blocage : rien n'est retourné à publier.
    assert len(calls) == 2
