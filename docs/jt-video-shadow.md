# JT vidéo ActuTV09 — prototype shadow (25/12/2026)

Objectif : un résumé vidéo court (≤ 32 s) sous l'article, **sur le site
seulement** (pas TikTok/YouTube). Cette PR ne publie rien : plan +
génération optionnelle, journal JSON, relecture humaine obligatoire.

## Agnes vérifié (docs officielles, 25/12/2026)
- `agnes-video-2.5-flash` : 720P uniquement, clips 4–12 s, 16:9 = 1280×704.
- Prix : **0 $/s en promotion « Angel User Trial » limitée** (catalogue
  0,025 $/s). Gratuit temporaire, fin selon annonces/facture du compte :
  ne pas construire un revenu dessus sans re-vérifier le prix.
- API : `POST https://apihub.agnes-ai.com/v1/videos`, suivi
  `GET /agnesapi?video_id=…&model_name=agnes-video-2.5-flash`, statut
  `completed` → champ `url`.
- CGU : Agnes ne revendique pas la propriété des sorties ; ne pas retirer
  l'étiquetage IA ; divulgation IA à la charge du publieur (texte inclus
  dans le plan). Compte personnel, non transférable.
- Limites gratuites rapportées : ~20 req/min texte, ~1 req/min vidéo
  (valeurs de référence juin 2026, dynamiques ensuite).

## Usage shadow
```bash
python jt_video.py                                  # article test intégré, plan seul
python jt_video.py --execute                        # clip test réel (clé requise)
python jt_video.py --article article.json          # vrai article, plan seul
AGNES_API_KEY=… python jt_video.py --article article.json --execute
```
Sans `--article`, un article de test intégré est utilisé (journal marqué
`article_source: "test"`) : le workflow GitHub Actions manuel
`python jt_video.py --execute` fonctionne donc tel quel pour le premier
clip de validation.
La clé se pose en secret GitHub `AGNES_API_KEY` (jamais en chat, jamais
dans le code). Sans clé ou en cas d'échec : rien n'est généré/publié.

## Reste avant toute mise en ligne (décisions utilisateur)
1. Créer le compte Agnes + poser le secret `AGNES_API_KEY`.
2. Workflow GitHub Actions manuel (fichier workflow non poussable par
   l'App GitHub) : `python jt_video.py --article … --execute`, journal
   en artefact.
3. Voix off : non incluse (script fourni ; TTS navigateur/FFmpeg à
   brancher après validation visuelle d'un premier clip).
4. Intégration article WordPress + preuve mobile/PC, seulement après
   relecture d'un clip réel et accord explicite.
