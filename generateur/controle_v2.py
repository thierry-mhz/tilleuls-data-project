#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Contrôles du jeu de données v2 - Clinique des Tilleuls.

Usage :
    python controle_v2.py --dossier donnees_v2 [--v1 donnees_essai_rendez_vous_2025.csv]

Quatre blocs :
  A. Non-régression v1 : mêmes formules, mêmes totaux de contrôle (27 010 / 2 770 / 2 353 / 1 413 / 339 ; 9,30 % ; 15,94 %)
  B. Invariants du fichier "propre" (vérité terrain) : ce qui doit TOUJOURS être vrai
  C. Détection des anomalies du fichier brut avec des règles simples, comparée au catalogue (rappel / précision)
  D. Retrouver l'effet caché des rappels par différence-de-différences, comparé à la vérité terrain

Code de sortie : 0 si tout est OK, 1 sinon. Dépendances : pandas, numpy.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

import numpy as np
import pandas as pd

STATUTS = ["HONORE", "ABSENT", "ANNULE_PATIENT_TARDIF", "ANNULE_PATIENT_ANTICIPE", "ANNULE_CLINIQUE"]
V1_TOTAUX = {"HONORE": 27010, "ABSENT": 2770, "ANNULE_PATIENT_TARDIF": 2353,
             "ANNULE_PATIENT_ANTICIPE": 1413, "ANNULE_CLINIQUE": 339}
V1_TAUX_ABSENCE = 0.0930
V1_TAUX_PERDUS = 0.1594

RESULTATS = []


def verifie(ok: bool, libelle: str, detail: str = ""):
    RESULTATS.append(bool(ok))
    print(("  [OK]   " if ok else "  [ECHEC]") + " " + libelle + (("  -> " + detail) if detail else ""))


def kpis(statuts: pd.Series) -> dict:
    c = statuts.value_counts()
    h, a = c.get("HONORE", 0), c.get("ABSENT", 0)
    t = c.get("ANNULE_PATIENT_TARDIF", 0)
    return {
        "taux_absence": a / (h + a) if (h + a) else np.nan,
        "taux_creneaux_perdus": (a + t) / (h + a + t) if (h + a + t) else np.nan,
    }


def lire(dossier, nom, sous=""):
    return pd.read_csv(os.path.join(dossier, sous, nom), encoding="utf-8-sig", dtype=str, keep_default_na=False)


# ----------------------------------------------------------------------------
def bloc_a(v1_chemin, brut):
    print("\nA. Non-régression v1 (mêmes formules)")
    if v1_chemin and os.path.exists(v1_chemin):
        v1 = pd.read_csv(v1_chemin, encoding="utf-8-sig", dtype=str, keep_default_na=False)
        c = v1["statut"].value_counts().to_dict()
        verifie(all(c.get(s, 0) == n for s, n in V1_TOTAUX.items()), "totaux de contrôle v1 retrouvés", str({s: c.get(s, 0) for s in V1_TOTAUX}))
        k = kpis(v1["statut"])
        verifie(abs(k["taux_absence"] - V1_TAUX_ABSENCE) < 5e-5, "taux d'absence v1 = 9,30 %", "%.4f" % k["taux_absence"])
        verifie(abs(k["taux_creneaux_perdus"] - V1_TAUX_PERDUS) < 5e-5, "taux de créneaux perdus v1 = 15,94 %", "%.4f" % k["taux_creneaux_perdus"])
    else:
        print("  (fichier v1 non fourni : option --v1 pour re-vérifier les totaux de contrôle)")
    verifie(set(brut["statut"].unique()) - {""} <= set(STATUTS), "v2 : seulement les 5 statuts validés (hors statut manquant injecté)")
    k2 = kpis(brut.loc[brut["statut"] != "", "statut"])
    print("         v2 brut : absence %.2f %% | créneaux perdus %.2f %%" % (100 * k2["taux_absence"], 100 * k2["taux_creneaux_perdus"]))


def bloc_b(dossier):
    print("\nB. Invariants du fichier propre (vérité terrain)")
    p = lire(dossier, "fact_rendez_vous_propre.csv", "verite_terrain")
    cal = lire(dossier, "dim_calendrier.csv")
    fer = lire(dossier, "fermetures_cliniques.csv")
    dt = pd.to_datetime(p["date_heure_rendez_vous"])
    verifie(p["id_rendez_vous"].is_unique, "id_rendez_vous unique")
    verifie(set(p["statut"]) <= set(STATUTS), "statuts tous valides, aucun vide")
    verifie((dt.dt.dayofweek < 5).all(), "aucun rendez-vous le week-end")
    feries = set(cal.loc[cal["est_ferie"] == "1", "date"])
    verifie(not dt.dt.strftime("%Y-%m-%d").isin(feries).any(), "aucun rendez-vous un jour férié")
    clos = set()
    for _, r in fer.iterrows():
        cibles = p["clinique"].unique() if r["clinique"] == "TOUTES" else [r["clinique"]]
        for d in pd.date_range(r["date_debut"], r["date_fin"]):
            for c in cibles:
                clos.add((c, d.strftime("%Y-%m-%d")))
    verifie(not any(x in clos for x in zip(p["clinique"], dt.dt.strftime("%Y-%m-%d"))), "aucun rendez-vous pendant une fermeture")
    verifie((pd.to_datetime(p["date_reservation"]) <= dt.dt.normalize()).all(), "réservation toujours avant le rendez-vous")
    ann = p["date_heure_annulation"]
    pas_annule = p["statut"].isin(["HONORE", "ABSENT"])
    verifie((ann[pas_annule] == "").all(), "pas de date d'annulation sur HONORE / ABSENT")
    verifie((ann[~pas_annule] != "").all(), "date d'annulation présente sur tous les statuts annulés")
    a = p[~pas_annule].copy()
    ecart = (pd.to_datetime(a["date_heure_rendez_vous"]) - pd.to_datetime(a["date_heure_annulation"])).dt.total_seconds() / 60
    verifie((ecart > 0).all(), "annulation toujours avant le rendez-vous")
    pat = a["statut"].str.startswith("ANNULE_PATIENT")
    incoh = ((a["statut"] == "ANNULE_PATIENT_TARDIF") & (ecart >= 2880)) | ((a["statut"] == "ANNULE_PATIENT_ANTICIPE") & (ecart < 2880))
    verifie(not incoh.any(), "règle des 48 h : statut TARDIF/ANTICIPE cohérent avec les dates", "%d annulations patient testées" % pat.sum())
    sans_conflit = ~p.assign(dt=dt)[~p["statut"].isin(["ANNULE_PATIENT_TARDIF", "ANNULE_PATIENT_ANTICIPE", "ANNULE_CLINIQUE"])].duplicated(["id_patient_fictif", "dt"]).any()
    verifie(sans_conflit, "aucun patient à deux endroits au même instant")
    # capacité : un créneau = au plus un rendez-vous "vivant" ; une ré-attribution suit toujours une annulation
    vivants = p[~p["statut"].isin(["ANNULE_PATIENT_TARDIF", "ANNULE_PATIENT_ANTICIPE", "ANNULE_CLINIQUE"])]
    verifie(vivants["id_creneau"].is_unique, "un créneau n'a jamais deux rendez-vous honorables en même temps")
    re_ = p[p["est_reattribution"] == "1"]
    orig = p.set_index("id_rendez_vous")
    ok_ref = re_["id_rdv_remplace"].isin(orig.index).all() and orig.loc[re_["id_rdv_remplace"], "statut"].str.startswith("ANNULE").all()
    verifie(ok_ref, "chaque ré-attribution remplace bien un rendez-vous annulé", "%d ré-attributions" % len(re_))
    m = re_.merge(p[["id_rendez_vous", "date_heure_annulation"]], left_on="id_rdv_remplace", right_on="id_rendez_vous", suffixes=("", "_orig"))
    verifie((pd.to_datetime(m["date_reservation"]) >= pd.to_datetime(m["date_heure_annulation_orig"]).dt.normalize()).all(),
            "une ré-attribution est réservée après l'annulation qu'elle remplace")
    ouv = lire(dossier, "creneaux_ouverts.csv")
    verifie(p["id_creneau"].isin(set(ouv["id_creneau"])).all(), "tous les rendez-vous pointent vers un créneau ouvert")
    taux_rempl = p.loc[p["est_reattribution"] == "0", "id_creneau"].nunique() / len(ouv)
    verifie(0.80 <= taux_rempl <= 0.97, "remplissage des créneaux réaliste (ni 100 % ni vide)", "%.1f %%" % (100 * taux_rempl))


# ----------------------------------------------------------------------------
def normaliser_id(s: pd.Series) -> pd.Series:
    num = s.str.extract(r"(\d+)")[0]
    return "PAT-" + num.str.zfill(5)


def detecter(brut, cal, fer, cliniques_ref):
    """Règles de détection simples, volontairement naïves : ce que ferait un test dbt."""
    out = {}
    out["DOUBLON_EXACT"] = set(brut.index[brut.duplicated(keep="first")])
    out["STATUT_MANQUANT"] = set(brut.index[~brut["statut"].isin(STATUTS)])
    d_rdv = pd.to_datetime(brut["date_heure_rendez_vous"])
    out["RESERVATION_APRES_RDV"] = set(brut.index[pd.to_datetime(brut["date_reservation"]) > d_rdv.dt.normalize()])
    ann = pd.to_datetime(brut["date_heure_annulation"].replace("", np.nan))
    ecart = (d_rdv - ann).dt.total_seconds() / 60
    out["STATUT_INCOHERENT_DATES"] = set(brut.index[((brut["statut"] == "ANNULE_PATIENT_TARDIF") & (ecart >= 2880)) |
                                                     ((brut["statut"] == "ANNULE_PATIENT_ANTICIPE") & (ecart < 2880))])
    out["CLINIQUE_ORTHOGRAPHE"] = set(brut.index[~brut["clinique"].isin(cliniques_ref)])
    clin_norm = brut["clinique"].str.strip().str.replace(" ", "_").str.lower().map({c.lower(): c for c in cliniques_ref})
    feries = set(cal.loc[cal["est_ferie"] == "1", "date"])
    clos = set()
    for _, r in fer.iterrows():
        cibles = cliniques_ref if r["clinique"] == "TOUTES" else [r["clinique"]]
        for d in pd.date_range(r["date_debut"], r["date_fin"]):
            for c in cibles:
                clos.add((c, d.strftime("%Y-%m-%d")))
    jours = d_rdv.dt.strftime("%Y-%m-%d")
    out["RDV_JOUR_FERME"] = set(brut.index[jours.isin(feries) | pd.Series([(c, j) in clos for c, j in zip(clin_norm, jours)], index=brut.index)])
    out["ANNULATION_SUR_HONORE"] = set(brut.index[brut["statut"].isin(["HONORE", "ABSENT"]) & (brut["date_heure_annulation"] != "")])
    out["FORMAT_ID_PATIENT"] = set(brut.index[~brut["id_patient_fictif"].str.match(r"^PAT-\d{5}$")])
    # conflit : même patient (identifiant normalisé), même instant, deux lignes vivantes
    vivant = ~brut["statut"].isin(["ANNULE_PATIENT_TARDIF", "ANNULE_PATIENT_ANTICIPE", "ANNULE_CLINIQUE"])
    b = brut.assign(pid=normaliser_id(brut["id_patient_fictif"]), dtr=brut["date_heure_rendez_vous"], cn=clin_norm)[vivant & ~brut.duplicated(keep="first")]
    dupl = b[b.duplicated(["pid", "dtr"], keep=False)]
    out["CONFLIT_PATIENT"] = set(dupl.index)
    return out


def bloc_c(dossier):
    print("\nC. Détection des anomalies injectées (règles simples vs catalogue)")
    brut = lire(dossier, "fact_rendez_vous.csv")
    cat = lire(dossier, "catalogue_anomalies.csv")
    cal = lire(dossier, "dim_calendrier.csv")
    fer = lire(dossier, "fermetures_cliniques.csv")
    refs = list(lire(dossier, "dim_clinique.csv")["clinique"])
    det = detecter(brut, cal, fer, refs)
    # on repère une ligne brute par (id_rendez_vous) ; les doublons ont le même id : on compare au niveau id
    ids_det = {t: set(brut.loc[list(ix), "id_rendez_vous"]) for t, ix in det.items()}
    print("  %-26s %9s %9s %9s %9s" % ("type", "cataloguées", "détectées", "rappel", "précision"))
    for t, g in cat.groupby("type_anomalie"):
        vrai = set(g["id_rendez_vous"])
        trouve = ids_det.get(t, set())
        inter = len(vrai & trouve)
        rappel = inter / len(vrai) if vrai else 1.0
        prec = inter / len(trouve) if trouve else 1.0
        print("  %-26s %9d %9d %8.0f%% %8.0f%%" % (t, len(vrai), len(trouve), 100 * rappel, 100 * prec))
        seuil = 0.90 if t == "CONFLIT_PATIENT" else 0.97
        verifie(rappel >= seuil, "%s : rappel >= %.0f %%" % (t, 100 * seuil))
    total_cat = len(cat)
    print("  total d'anomalies cataloguées : %d sur %d lignes brutes (%.2f %%)" % (total_cat, len(brut), 100 * total_cat / len(brut)))


def bloc_d(dossier):
    print("\nD. Retrouver l'effet caché des rappels (différence-de-différences)")
    p = lire(dossier, "fact_rendez_vous_propre.csv", "verite_terrain")
    vrais = json.load(open(os.path.join(dossier, "verite_terrain", "effets_vrais.json"), encoding="utf-8"))
    p = p[p["statut"].isin(["HONORE", "ABSENT"])].copy()
    p["dt"] = pd.to_datetime(p["date_heure_rendez_vous"])
    p["absent"] = (p["statut"] == "ABSENT").astype(float)
    controle = "Clinique_Tilleuls_Nord"
    for traite, v in vrais["effets_rappel"].items():
        debut = pd.Timestamp(v["date_debut"])
        pre0 = debut - pd.DateOffset(months=12)
        fin = pd.Timestamp("2025-12-31 23:59")
        res = {}
        for cl in (traite, controle):
            g = p[p["clinique"] == cl]
            pre = g[(g["dt"] >= pre0) & (g["dt"] < debut)]["absent"]
            post = g[(g["dt"] >= debut) & (g["dt"] <= fin)]["absent"]
            res[cl] = (pre, post)
        d_t = res[traite][1].mean() - res[traite][0].mean()
        d_c = res[controle][1].mean() - res[controle][0].mean()
        did = (d_t - d_c) * 100
        var = sum(x.var(ddof=1) / len(x) for cl in res for x in res[cl])
        se = 100 * np.sqrt(var)
        vrai = v["ITT_points"]
        naif = d_t * 100
        print("  %s (début %s)" % (traite, v["date_debut"]))
        print("      avant/après naïf : %+.2f pts | DiD avec Nord comme témoin : %+.2f pts (± %.2f) | vérité (ITT) : %+.2f pts" % (naif, did, 1.96 * se, vrai))
        verifie(abs(did - vrai) <= max(2.0 * se, 1.0), "%s : DiD proche de l'effet vrai" % traite)
        verifie(did < 0 and did + 1.96 * se < 0, "%s : effet des rappels statistiquement visible (baisse)" % traite)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dossier", default="donnees_v2")
    ap.add_argument("--v1", default=None, help="chemin du CSV v1 pour re-vérifier les totaux de contrôle")
    a = ap.parse_args()
    brut = lire(a.dossier, "fact_rendez_vous.csv")
    bloc_a(a.v1, brut)
    bloc_b(a.dossier)
    bloc_c(a.dossier)
    bloc_d(a.dossier)
    ok = sum(RESULTATS)
    print("\nRésultat : %d / %d contrôles réussis" % (ok, len(RESULTATS)))
    sys.exit(0 if all(RESULTATS) else 1)


if __name__ == "__main__":
    main()
