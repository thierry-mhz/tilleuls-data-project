# Projet Clinique des Tilleuls - données, pipeline et analyse (100 % synthétique)

Mission de consultant fictive : réduire les rendez-vous non honorés d'un réseau de 3 cliniques.
Feuille de route et questions d'enquête : voir `generateur/README_jeu_v2.md`.

## Structure
```
generateur/   fabrique le jeu de données (graine fixe) et le contrôle  [contient des spoilers]
data/         CSV générés (non versionnés, régénérables)
ingestion/    chargement du brut dans PostgreSQL (étape 1)
sql/          création de la base et des schémas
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
