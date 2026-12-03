"""
Étape 1 - Charge les CSV de data/ dans le schéma raw de PostgreSQL, SANS rien corriger.

Règles de la zone brute :
  - une table par fichier CSV, mêmes noms de colonnes ;
  - toutes les colonnes en texte (on ne "répare" rien : une date invalide doit rester visible) ;
  - une colonne _charge_le pour savoir quand la ligne est arrivée ;
  - rejouable : on peut relancer le script à tout moment (même après dbt), il recharge tout proprement.
Les cases vides des CSV deviennent NULL dans PostgreSQL.
Le dossier data/verite_terrain/ n'est volontairement PAS chargé (spoiler).

Usage :  python ingestion/charger_raw.py
"""
import csv
import sys
from pathlib import Path

from psycopg import sql

from connexion import RACINE, se_connecter

DOSSIER = RACINE / "data"
BOM = b"\xef\xbb\xbf"


def charger_fichier(cur, chemin: Path):
    table = chemin.stem
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        colonnes = next(csv.reader(f))
    cur.execute("""SELECT column_name FROM information_schema.columns
                   WHERE table_schema = 'raw' AND table_name = %s AND column_name <> '_charge_le'
                   ORDER BY ordinal_position""", (table,))
    existantes = [r[0] for r in cur.fetchall()]
    if existantes == colonnes:
        # Même structure : on VIDE la table et on recharge. Les vues dbt qui la lisent restent en place.
        cur.execute(sql.SQL("TRUNCATE raw.{}").format(sql.Identifier(table)))
    else:
        # Nouvelle table, ou structure changée : on (re)crée. CASCADE retire les vues dbt dépendantes (dbt les recrée).
        cur.execute(sql.SQL("DROP TABLE IF EXISTS raw.{} CASCADE").format(sql.Identifier(table)))
        defs = [sql.SQL("{} text").format(sql.Identifier(c)) for c in colonnes]
        defs.append(sql.SQL("_charge_le timestamptz NOT NULL DEFAULT now()"))
        cur.execute(sql.SQL("CREATE TABLE raw.{} ({})").format(sql.Identifier(table), sql.SQL(", ").join(defs)))
    commande = sql.SQL("COPY raw.{} ({}) FROM STDIN WITH (FORMAT csv, HEADER true)").format(
        sql.Identifier(table), sql.SQL(", ").join(sql.Identifier(c) for c in colonnes))
    with cur.copy(commande) as copie, open(chemin, "rb") as brut:
        premier = True
        while bloc := brut.read(1 << 20):
            if premier and bloc.startswith(BOM):
                bloc = bloc[len(BOM):]
            premier = False
            copie.write(bloc)
    cur.execute(sql.SQL("SELECT count(*) FROM raw.{}").format(sql.Identifier(table)))
    return table, cur.fetchone()[0]


def main():
    fichiers = sorted(DOSSIER.glob("*.csv"))
    if not fichiers:
        sys.exit("Aucun CSV dans data/. Lance d'abord :\n"
                 "  python generateur/generer_jeu_v2.py --params generateur/parametres_simulation.json --sortie data")
    with se_connecter() as conn, conn.cursor() as cur:
        cur.execute("CREATE SCHEMA IF NOT EXISTS raw")
        for f in fichiers:
            table, n = charger_fichier(cur, f)
            print(f"  raw.{table:<22} {n:>8} lignes")
        conn.commit()
    print("Chargement terminé. Vérifie avec : python ingestion/verifier_raw.py")


if __name__ == "__main__":
    main()
