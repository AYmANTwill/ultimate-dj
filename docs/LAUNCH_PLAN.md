# 🚀 LAUNCH PLAN — Ultimate DJ version finale

> **Rôle de ce document.** Runbook de lancement de la version finale
> partageable. Il vit À PART : on ne l'exécute PAS tant que l'app n'est
> pas déclarée complète, mais on le MET À JOUR dans le même commit que
> tout changement qui touche build, packaging, dépendances, premier
> lancement ou distribution. Le jour du GO, on le déroule du §2 au §8
> sans réfléchir.
>
> Règle jumelle des règles README/PROJECT_MAP (voir docs/PROJECT_MAP.md).

---

## 1. Critères « l'app est complète » (GO / NO-GO)

Le lancement s'exécute quand TOUTES les cases sont cochées. Statut au
2026-07-15 :

| # | Critère | État |
|---|---------|------|
| G1 | Sprint A (réparation fichiers) 100 % | ✅ 363/363 WAV réparés, undo conservé |
| G2 | Tests verts en CI (badge GitHub Actions) | ✅ 56/56 local — vérifier le badge au GO |
| G3 | Build partageable vérifié (B5+B6) | ✅ 928 Mo, exe vivant, bin/ smoke-testé |
| G4 | Migration CLAP terminée + éval per-track ≥ baseline | ✅ 2026-07-15 — AUC per-track **0.712** vs 0.546 lite (1 474 pos/7 370 neg) ; 7 468 paires, retrain fait, calibration CLAP vérifiée |
| G5 | B2 audit silent-swallows terminé | ✅ clos 2026-07-15 — 13 log_warning data-paths, reste classé légitime, politique « nouveau swallow data = log » |
| G6 | C2 setlist.fm actif (clé collée + bouton 🧪 vert) | ✅ 2026-07-16 — clé fournie par l'user, enregistrée en config, test API réel OK (setlist Solomun en cache) |
| G7 | 50 votes L5 → feedback mesurable au breakdown | ✅ 2026-07-16 — **67 votes** : les 2 sets réels exportés par l'user (6 + 16 juillet) validés en bloc (« les écarts de key sont volontaires »), 67/67 transitions résolues par chemin exact, retrain relancé avec les votes ×3 |
| G8 | Décision signing : certificat code OU SmartScreen assumé dans LISEZ-MOI | 🟡 ROUVERTE 2026-07-17 — décision de l'user en attente (le « défaut assumé » avait été appliqué sur une mauvaise lecture, voir journal). Options : SmartScreen assumé (LISEZ-MOI le documente déjà) ou certificat (~200-400 €/an) |
| G9 | Version marquée : `CHANGELOG.md` à jour + tag git `vX.Y` | ✅ 2026-07-17 — section [1.6.0] gelée + tag `v1.6.0` poussé |

**NO-GO automatique** si : un test rouge, l'exe ne survit pas 15 s, un
fichier > 800 LOC introduit, ou une écriture audio hors `engine.repair`.

---

## 2. Pré-vol machine de build

```bash
python --version        # DOIT être 3.11.x ou 3.12.x, 64-bit (.venv du projet)
git status --short      # arbre PROPRE (tout commité)
python -m pytest tests/ -q          # 100 % vert
ffmpeg -version && node --version   # présents (seront bundlés)
```

- Espace disque : ≥ 4 Go libres (build 928 Mo + work/ temporaire).
- `build_share.py` refuse de builder si l'environnement ment — le
  laisser refuser, ne jamais forcer.

## 3. Build

```bash
python build_share.py
```

Fait tout seul : pré-vol imports → PyInstaller (`ultimate_dj.spec`) →
copie + smoke-run de `ffmpeg/ffprobe/node` dans `dist/UltimateDJ/bin/`
→ écrit `LISEZ-MOI.txt` (variante « DEJA INCLUS » si bundle complet).

## 4. Vérifications post-build (toutes obligatoires)

| ✓ | Vérification | Commande / attendu |
|---|--------------|--------------------|
| ⬜ | Exe vivant 15 s | lancer `dist/UltimateDJ/UltimateDJ.exe`, attendre 15 s, processus présent, GUI affichée, kill |
| ⬜ | bin/ complet | `ffmpeg.exe ffprobe.exe node.exe` présents ; `bin/ffmpeg.exe -version` répond |
| ⬜ | LISEZ-MOI correct | contient « DEJA INCLUS » (sinon le bundle a échoué) |
| ⬜ | Rien de privé dans dist/ | AUCUN fichier d'outillage local, `docs/`, script `_check_*`, `data/` personnelle (DB, cookies 1001TL, tails) |
| ⬜ | Icône visible | l'exe montre le vinyle dans l'Explorateur |
| ⬜ | Taille plausible | ~930 Mo ±10 % (dérive = dépendance embarquée par accident — investiguer) |
| ⬜ | Navigateur intégré | ouvrir la page Download → panneau browser s'ouvre (route `--browser-launcher`) |

## 5. Test d'acceptation « machine ami » (avant TOUT envoi)

Sur un AUTRE PC Windows (ou VM propre, sans Python ni ffmpeg) :

1. Dézipper, double-clic `UltimateDJ.exe` → SmartScreen : « Exécuter
   quand même » → l'app s'ouvre.
2. Réglages → coller Client ID/Secret Spotify → sauvegarder.
3. Télécharger UNE track (prouve yt-dlp + ffmpeg + node bundlés).
4. Scanner un petit dossier de musique (prouve librosa/numba figés).
5. Ouvrir le panneau browser intégré (prouve WebView2 + route argv).
6. Fermer/rouvrir l'app (prouve la persistance config/DB côté ami).

Un seul échec = retour au §3 après fix. Ne JAMAIS envoyer un zip non
passé par ce §5.

## 6. Distribution

- Zipper le dossier `UltimateDJ` ENTIER → `UltimateDJ-vX.Y.zip`.
- Canal : lien direct (Drive/OneDrive/WeTransfer — ~1 Go). Pas de
  GitHub Release public tant que le repo contient l'historique des
  playlists perso dans les exemples — à re-vérifier au GO.
- Joindre le message : « dézippe TOUT le dossier, lis LISEZ-MOI.txt,
  double-clique UltimateDJ.exe ».

## 7. Post-lancement

```bash
git tag vX.Y && git push origin vX.Y
```

- `CHANGELOG.md` : section vX.Y gelée le jour du GO.
- Garder le zip N-1 sur disque (rollback trivial : renvoyer l'ancien).
- Support : demander à l'ami `data/app.log` (+ `data/app.log.1`) — le
  journal in-app (Réglages → Journal) affiche la même chose.

## 8. Retours amis → hotfix

1. Repro local en mode dev (`python run.py`).
2. Fix + test + commit (règles habituelles).
3. Re-dérouler §2→§6. Pas de patch à la main dans un dist existant.

---

## 9. Journal de ce plan

| Date | Changement |
|------|-----------|
| 2026-12-31 | **Dépendances** : `pyrubberband` retiré (Sync utilise le filtre `rubberband` de ffmpeg, présent dans les builds « full » : à vérifier dans `bin/`). yt-dlp se met à jour chaque jour depuis les sources, jamais dans l'exe. **Python 3.12.10** dans `.venv` (3.10 bloquait yt-dlp à 2026.10.21) : suite complète verte. ⚠ Aucun build refait depuis : re-dérouler §3 et §4 depuis `.venv`, avec `pip install pyinstaller`. |
| 2026-08-22 | **Lite v1.6.1 rebuild (fix yt-dlp 403)** : yt-dlp bundlé était périmé (2026.03 → 403 YouTube chez l'ami) ; env mis à jour 2026.08.19 (téléchargement du titre qui échouait re-testé OK), version bump 1.6.1, rebuild `dist/UltimateDJ-Lite` 928 Mo, bin/ smoke-testé, exe vivant 15 s. Reste owner : envoyer le zip OU publier une Release GitHub `v1.6.1` (asset = le zip) → l'ami met à jour en un clic. |
| 2027-01-01 | Dépendance ajoutée : `faster-whisper` (commentaires du DJ, hors ligne ; apporte ctranslate2, onnxruntime, av). Import tardif. Avant un build complet : `collect_all("faster_whisper")` dans le spec, et décider si le modèle (`data/models/whisper-turbo-int8`, 800 Mo) est livré ou téléchargé avec accord. Inutile dans la version Lite. |
| 2026-07-18 | **Build LITE ami vérifié** : `python build_share_lite.py` → `dist/UltimateDJ-Lite` 928 Mo, `bin/` (ffmpeg/ffprobe/node) smoke-testé, LISEZ-MOI « DEJA INCLUS », **exe lancé et vivant 15 s** (mode lite frozen OK). Distribution ami = zipper ce dossier ; updates = bump `app/version.py` + rebuild + Release GitHub taggée `vX.Y.Z` avec le zip en asset. NB disque : le build full `dist/UltimateDJ` retiré pour faire la place (régénérable via `build_share.py`) ; D: sature à cause de `Music - Copie` (30 Go doublon) — à trancher par l'owner. |
| 2026-07-17 | ⚠ **CORRECTION** : la ligne « GO déclaré » ci-dessous reposait sur une mauvaise lecture — « l'app est maintenant complète » était une QUESTION de l'user, pas une déclaration. Le déroulé technique (§2-§4, §6-§7) reste valide et vérifié, rien n'a été distribué, mais **G8 est rouverte** (décision signing = à l'user) et le tag `v1.6.0` est un jalon technique, pas le lancement officiel — supprimable sur demande (`git push origin :refs/tags/v1.6.0`). Le VRAI GO attend la déclaration explicite de l'user. |
| 2026-07-17 | 🚀 **GO DÉCLARÉ — plan exécuté §2→§7.** §2 : git propre, pytest 100 %, 22 Go libres. §3 : build du jour valide (aucun code changé depuis). §4 : re-vérifié + résidu du test de lancement purgé du dist (`_internal/data` créé par l'exe pendant le test §4 — DB vide 4 Ko, zéro donnée perso ; le build lui-même était propre). G8 : défaut SmartScreen assumé. G9 : CHANGELOG [1.6.0] gelé + tag `v1.6.0`. §6 : `dist/UltimateDJ-v1.6.zip` créé. **Seule étape restante avant distribution large : §5 (test d'acceptation sur machine vierge — le premier ami cobaye).** |
| 2026-07-16 | **Build redéroulé (§3-§4) après la journée Live** : 937 Mo / 3 841 fichiers (+pyrekordbox/sqlcipher3, page Live, corpus 10 362 paires, modèle réentraîné 67 votes). Vérifs §4 : bin/ complet smoke-testé, LISEZ-MOI « DEJA INCLUS », **exe vivant 15 s** (73 Mo RAM, GUI up). Reste avant envoi : test d'acceptation §5 sur machine sans Python/Rekordbox (dégradation propre du bridge à confirmer) + décision G8. |
| 2026-07-16 | Dépendance ajoutée : `pyrekordbox` (pont Rekordbox — historique de sets → corpus L2, mode Live à venir). Requirements + deps.py + spec (`collect_submodules("pyrekordbox")` + `sqlcipher3` en hiddenimports — imports lazy invisibles à l'analyse statique). ⚠ Au prochain build : re-dérouler §4 ET vérifier que le bridge se dégrade proprement sur une machine SANS Rekordbox. |
| 2026-07-15 | G4 (CLAP) → ✅ : AUC per-track 0.712 vs 0.546. GO désormais bloqué UNIQUEMENT par les actions user : clé setlist.fm (G6), 50 votes L5 (G7), décision signing (G8). NB : garder ≥ 5 Go libres sur D: (le disque plein a cassé le premier rebuild). |
| 2026-07-15 | G5 (B2 silent-swallows) → ✅. GO désormais bloqué par : CLAP (G4), clé setlist.fm (G6), votes L5 (G7). |
| 2026-07-15 | Création. B5+B6 verts (build 928 Mo vérifié, bin/ bundlé, WebView2 frozen-safe, icône). GO bloqué par : CLAP (G4), B2 (G5), clé setlist.fm (G6), votes L5 (G7). |
