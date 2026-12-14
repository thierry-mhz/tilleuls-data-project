# Projet Clinique des Tilleuls - données, pipeline et analyse (100 % synthétique)

Mission de consultant fictive : réduire les rendez-vous non honorés d'un réseau de 3 cliniques.
Feuille de route et questions d'enquête : voir `generateur/README_jeu_v2.md`.

## Structure
```
generateur/   fabrique le jeu de données (graine fixe) et le contrôle  [contient des spoilers]
data/         CSV générés (non versionnés, régénérables)
ingestion/    chargement du brut dans PostgreSQL (étape 1)
sql/          création de la base et des schémas
dbt_tilleuls/ nettoyage et contrôles qualité avec dbt (étape 2)
scripts/      petits utilitaires (env.ps1)
```

## Étapes 0-1 : du dépôt vide au brut dans PostgreSQL (Windows, PowerShell)

1. **Dépôt** : crée un dépôt GitHub vide `tilleuls-data-project`, clone-le dans VS Code, copie ces fichiers dedans.
2. **Python** (dans le terminal de VS Code, à la racine du dépôt) :
   ```
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
   Si PowerShell refuse l'activation : `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, puis réessaie.
3. **Générer les données** :
   ```
   python generateur\generer_jeu_v2.py --params generateur\parametres_simulation.json --sortie data
   python generateur\controle_v2.py --dossier data
   ```
   Attendu : `33 / 33 contrôles réussis`.
4. **Mot de passe** : copie `.env.example` en `.env` et remplace le mot de passe par celui choisi à l'installation de PostgreSQL.
5. **Créer la base** (adapte `16` à ta version de PostgreSQL) :
   ```
   & "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -f sql\00_creer_base.sql
   & "C:\Program Files\PostgreSQL\16\bin\psql.exe" -U postgres -d tilleuls -f sql\01_creer_schemas.sql
   ```
   (Alternative : ouvrir pgAdmin, Query Tool, coller le contenu des deux fichiers.)
6. **Charger et vérifier** :
   ```
   python ingestion\charger_raw.py
   python ingestion\verifier_raw.py
   ```
   Attendu : `fact_rendez_vous 70929`, `tout est conforme`.
7. **Sauvegarder** : `git status` ne doit PAS montrer `.env` ni `data/`. Puis commit et push depuis VS Code.

## Règles de la zone brute
Toutes les colonnes sont en texte, rien n'est corrigé, les cases vides deviennent NULL, le script est rejouable.
Les anomalies sont donc visibles dans la base (ex. 15 écritures différentes des 3 cliniques) : c'est le sujet de l'étape 2.

## Étape 2 : nettoyer et mesurer la qualité avec dbt (PowerShell)

```
pip install -r requirements.txt        # ajoute dbt (si erreur : utilise Python 3.12 ou 3.13)
. .\scripts\env.ps1                    # charge le mot de passe depuis .env (point + espace au début !)
cd dbt_tilleuls
dbt debug                              # doit finir par "All checks passed!"
dbt build                              # construit les modèles ET lance les tests
```
Résultat attendu : `ERROR=0` et `WARN=5` (les 5 avertissements montrent les défauts du BRUT, c'est voulu).
Puis regarde les résultats dans PostgreSQL :
```sql
select * from qualite.qualite_vs_catalogue;   -- bulletin de notes du nettoyage
select * from qualite.bilan_nettoyage;        -- conservé / corrigé / rejeté / doublon
select * from qualite.rdv_quarantaine limit 20;
select count(*) from staging.stg_rdv_propre;  -- la table propre, prête pour l'étape 3
```
Principe : **corriger** quand on sait quoi faire (doublon, écriture de clinique, format d'identifiant, règle des 48 h) ;
**mettre en quarantaine** quand on ne peut pas deviner (statut manquant, réservation après le rendez-vous, jour fermé, annulation sur un rendez-vous honoré, patient à deux endroits).

## Étape 3 : règles métier et modèle en étoile (marts)

Une seule fois : copie ton fichier v1 dans `data\v1_rendez_vous.csv`, puis recharge le brut.
```
Copy-Item C:\chemin\vers\donnees_essai_rendez_vous_2025.csv data\v1_rendez_vous.csv
python ingestion\charger_raw.py
. .\scripts\env.ps1
cd dbt_tilleuls
dbt build
```
Résultat attendu : `ERROR=0` et `WARN=5`. Sans le fichier v1 : `dbt build --exclude tag:v1`.

Ce que tu obtiens dans PostgreSQL (schéma `marts`) :

| Table | Rôle |
|---|---|
| `fct_rendez_vous` | 1 ligne par rendez-vous propre ; indicateurs 0/1 (honoré, absent, tardif, perdu, réattribué, perdu net) et recette perdue (hypothèse) |
| `fct_creneaux` | 1 ligne par créneau ouvert ; issue finale (honoré, absent, annulé sans réattribution, non réservé, à vérifier) |
| `dim_clinique`, `dim_specialite`, `dim_medecin`, `dim_patient`, `dim_calendrier` | les axes d'analyse |
| `kpi_mensuel` | KPI par mois x clinique x spécialité (source du futur Power BI) |
| `mart_analyse_rdv` | table à plat pour l'analyse statistique (étape 4) |

Contrôle de non-régression : `select * from qualite.v1_non_regression;` doit afficher 27 010 / 2 770 / 2 353 / 1 413 / 339, 0,0930 et 0,1594.
Les formules vivent à UN seul endroit : `macros/kpi.sql`.

## Étape 4 : analyser les facteurs d'absence (Python)

```
pip install -r requirements.txt            # ajoute statsmodels, matplotlib, scipy
. .\scripts\env.ps1
cd dbt_tilleuls
dbt run --select mart_analyse_rdv          # le mart reçoit l'identifiant patient (nouveau)
cd ..
python analyse\etape4_facteurs.py          # environ 1 minute
```
Les résultats arrivent dans `analyse\sorties\` : ouvre `rapport_etape4.md` (aperçu Markdown de VS Code : Ctrl+Maj+V) et les images `.png`.
Ne regarde pas `parametres_simulation.json` ni `verite_terrain\` : on compare à l'étape 12.

## Étape 5 : mesurer l'effet du programme de rappels (Python)

```
. .\scripts\env.ps1
python analyse\etape5_rappels.py          # environ 20 secondes
```
Résultats dans `analyse\sorties\` : ouvre `rapport_etape5.md` (aperçu : Ctrl+Maj+V) et les images `q3_*.png`, `q4_*.png`.
Idée : Nord n'a jamais eu de rappels, il sert de témoin. Effet = évolution de la clinique avec rappels moins évolution de Nord (différence-de-différences).
Toujours pas de `verite_terrain\` avant l'étape 12.


## Étape 6 : jours et périodes atypiques, et décision sur les KPI (dbt + Python)

```
. .\scripts\env.ps1
python analyse\etape6_evenements.py       # environ 15 secondes
```
Ouvre `analyse\sorties\rapport_etape6.md` et les images `q5_*.png`. Le script **détecte** des épisodes ; **toi** tu décides.

1. Pour chaque épisode, écris dans `analyse\conclusions_etape6.md` : quoi, quand, combien, cause **à confirmer** (jamais affirmée), et ton choix (garder ou exclure des KPI) avec la raison.
2. Recopie les épisodes que tu retiens dans `dbt_tilleuls\seeds\evenements_valides.csv` (modèle : `analyse\sorties\q5_episodes_candidats.csv`). Remplace `A_DECIDER` par `GARDER_ET_ANNOTER` ou `EXCLURE_DES_KPI`.
   Tant qu'il reste `A_DECIDER`, `dbt build` s'arrête exprès : c'est le garde-fou pour t'obliger à trancher.
3. Puis :
```
cd dbt_tilleuls
dbt build
cd ..
```
4. Compare dans pgAdmin : `marts.kpi_mensuel` (tout) et `marts.kpi_mensuel_hors_evenements` (sans les événements exclus).

Le fichier livré est volontairement **vide** (juste l'en-tête) : `dbt build` passe tel quel, sans événement.
