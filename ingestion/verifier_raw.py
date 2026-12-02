"""
Étape 1 - Vérifie que la base contient exactement ce que contiennent les CSV.
Compare le nombre de lignes fichier par fichier, puis montre un premier coup d'oeil sur les statuts.

Usage :  python ingestion/verifier_raw.py
"""
import csv
import sys

from psycopg import sql

from connexion import RACINE, se_connecter

DOSSIER = RACINE / "data"


def lignes_csv(chemin):
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        return sum(1 for _ in csv.reader(f)) - 1


def main():
    ok = True
    with se_connecter() as conn, conn.cursor() as cur:
        print("Nombre de lignes : fichier CSV  vs  table PostgreSQL")
        for f in sorted(DOSSIER.glob("*.csv")):
            attendu = lignes_csv(f)
            cur.execute(sql.SQL("SELECT count(*) FROM raw.{}").format(sql.Identifier(f.stem)))
            obtenu = cur.fetchone()[0]
            bon = attendu == obtenu
            ok &= bon
            print(f"  [{'OK' if bon else 'ECHEC'}] {f.stem:<22} {attendu:>8} vs {obtenu:>8}")
        print("\nStatuts dans raw.fact_rendez_vous (NULL = statut manquant, voir catalogue d'anomalies) :")
        cur.execute("SELECT coalesce(statut, 'NULL'), count(*) FROM raw.fact_rendez_vous GROUP BY 1 ORDER BY 2 DESC")
        for statut, n in cur.fetchall():
            print(f"  {statut:<26} {n:>8}")
        cur.execute("SELECT count(*) - count(DISTINCT id_rendez_vous) FROM raw.fact_rendez_vous")
        print(f"\nIdentifiants en double dans le brut : {cur.fetchone()[0]} (attendu : > 0, ce sont les doublons injectés)")
    print("\nRésultat :", "tout est conforme" if ok else "DIFFÉRENCES TROUVÉES")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
