#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Générateur du jeu de données SYNTHÉTIQUE v2 - Clinique des Tilleuls.

Usage :
    python generer_jeu_v2.py --params parametres_simulation.json --sortie donnees_v2

Dépendances : numpy, pandas (rien d'autre).
Reproductible : même graine + mêmes versions de numpy/pandas = mêmes fichiers.

Ce que le script fabrique (voir README_jeu_v2.md) :
  - des créneaux ouverts par médecin (capacité variable, congés, jours fériés, fermetures)
  - des rendez-vous avec patients, délais, canaux, rappels SMS (déployés par étapes)
  - des annulations datées (la règle des 48 h est CALCULÉE à partir des dates)
  - des créneaux ré-attribués après annulation
  - des événements (incident informatique, absence d'un médecin, perturbation de transports)
  - des anomalies de qualité injectées et cataloguées
  - une "vérité terrain" (effets réels) pour vérifier qu'une analyse les retrouve
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import date, timedelta

import numpy as np
import pandas as pd

TRANCHES_AGE = ["0-17", "18-29", "30-49", "50-64", "65+"]
CANAUX_CONTACT = ["SMS", "EMAIL", "AUCUN"]
CANAUX_RESA = ["EN_LIGNE", "TELEPHONE", "ACCUEIL"]
NOMS_JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
STATUTS_ANNULATION = ("ANNULE_CLINIQUE", "ANNULE_PATIENT_TARDIF", "ANNULE_PATIENT_ANTICIPE")
SEUIL_TARDIF_MIN = 48 * 60  # règle validée : moins de 48 h = tardive (jour même inclus)
RAPPEL_MIN_AVANT = 72 * 60  # le rappel part 72 h avant le rendez-vous


# ----------------------------------------------------------------------------
# Outils généraux
# ----------------------------------------------------------------------------
def sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def paques(annee: int) -> date:
    """Algorithme de Meeus/Jones/Butcher (calendrier grégorien)."""
    a = annee % 19
    b, c = divmod(annee, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    mois = (h + el - 7 * m + 114) // 31
    jour = (h + el - 7 * m + 114) % 31 + 1
    return date(annee, mois, jour)


def jours_feries(annee: int) -> dict:
    p = paques(annee)
    return {
        date(annee, 1, 1): "Jour de l'An",
        p + timedelta(days=1): "Lundi de Pâques",
        date(annee, 5, 1): "Fête du Travail",
        date(annee, 5, 8): "Victoire 1945",
        p + timedelta(days=39): "Ascension",
        p + timedelta(days=50): "Lundi de Pentecôte",
        date(annee, 7, 14): "Fête nationale",
        date(annee, 8, 15): "Assomption",
        date(annee, 11, 1): "Toussaint",
        date(annee, 11, 11): "Armistice 1918",
        date(annee, 12, 25): "Noël",
    }


def tirer_delais(rng, moyenne, maxi, n):
    """Délai de réservation (jours) : exponentielle tronquée."""
    d = np.floor(rng.exponential(moyenne, n)).astype(np.int64)
    mauvais = d > maxi
    while mauvais.any():
        d[mauvais] = np.floor(rng.exponential(moyenne, int(mauvais.sum()))).astype(np.int64)
        mauvais = d > maxi
    return d


def fmt_dt(minutes: np.ndarray) -> np.ndarray:
    """Minutes depuis 1970 -> 'AAAA-MM-JJ HH:MM' (vide si valeur négative)."""
    out = np.full(len(minutes), "", dtype=object)
    ok = minutes >= 0
    if ok.any():
        s = pd.to_datetime(minutes[ok].astype("datetime64[m]")).strftime("%Y-%m-%d %H:%M")
        out[ok] = np.asarray(s, dtype=object)
    return out


def fmt_date(jours: np.ndarray) -> np.ndarray:
    return np.asarray(pd.to_datetime(jours).strftime("%Y-%m-%d"), dtype=object)


# ----------------------------------------------------------------------------
# Calendrier, fermetures, congés, créneaux
# ----------------------------------------------------------------------------
def construire_calendrier(P):
    d0 = date.fromisoformat(P["periode"]["debut"])
    d1 = date.fromisoformat(P["periode"]["fin"])
    feries = {}
    for a in range(d0.year, d1.year + 1):
        feries.update(jours_feries(a))
    vac = [(date.fromisoformat(a), date.fromisoformat(b), n) for a, b, n in P["vacances_scolaires_zone_c"]]
    lignes = []
    for ts in pd.date_range(d0, d1, freq="D"):
        d = ts.date()
        nom_v = next((n for a, b, n in vac if a <= d <= b), "")
        lignes.append({
            "date": d.isoformat(),
            "annee": d.year,
            "mois": d.month,
            "jour_semaine": d.isoweekday(),
            "nom_jour": NOMS_JOURS[d.isoweekday() - 1],
            "est_jour_semaine": int(d.isoweekday() <= 5),
            "est_ferie": int(d in feries),
            "nom_ferie": feries.get(d, ""),
            "est_vacances_scolaires": int(nom_v != ""),
            "nom_vacances": nom_v,
        })
    return pd.DataFrame(lignes)


def construire_fermetures(P):
    df = pd.DataFrame(P["fermetures"], columns=["clinique", "date_debut", "date_fin", "motif"])
    return df


def jours_fermes_par_clinique(P, cal, fermetures):
    cliniques = list(P["cliniques"].keys())
    fermes = {c: set() for c in cliniques}
    fer = cal[cal.est_ferie == 1]["date"].tolist()
    for c in cliniques:
        fermes[c].update(date.fromisoformat(x) for x in fer)
    for _, r in fermetures.iterrows():
        cibles = cliniques if r.clinique == "TOUTES" else [r.clinique]
        d = date.fromisoformat(r.date_debut)
        fin = date.fromisoformat(r.date_fin)
        while d <= fin:
            for c in cibles:
                fermes[c].add(d)
            d += timedelta(days=1)
    return fermes


def construire_conges(rng, P, cal):
    """Congés des médecins : 1 bloc d'été + quelques blocs courts par an."""
    jours = [date.fromisoformat(x) for x in cal[(cal.est_jour_semaine == 1) & (cal.est_ferie == 0)]["date"]]
    cfg = P["conges_medecins"]
    annees = sorted({d.year for d in jours})
    lignes, ensemble = [], set()

    def bloc(med, debut_idx, n):
        bl = jours[debut_idx: debut_idx + n]
        if not bl:
            return
        lignes.append({"id_medecin": med, "date_debut": bl[0].isoformat(), "date_fin": bl[-1].isoformat(),
                       "motif": "Congés"})
        for d in bl:
            ensemble.add((med, d))

    for doc in P["medecins"]:
        for a in annees:
            idx_ete = [i for i, d in enumerate(jours) if d.year == a and date(a, 7, 8) <= d <= date(a, 8, 12)]
            if idx_ete:
                bloc(doc["id"], int(rng.choice(idx_ete)), cfg["bloc_ete_jours_ouvres"])
            idx_aut = [i for i, d in enumerate(jours)
                       if d.year == a and (date(a, 2, 1) <= d <= date(a, 6, 10) or date(a, 9, 15) <= d <= date(a, 11, 20))]
            for _ in range(cfg["nb_blocs_courts_par_an"]):
                if idx_aut:
                    bloc(doc["id"], int(rng.choice(idx_aut)), cfg["bloc_court_jours_ouvres"])
    return pd.DataFrame(lignes), ensemble


def construire_creneaux(P, cal, fermes, conges):
    cr = P["creneaux"]
    pas = cr["duree_min"]
    matin = [cr["matin"]["debut_minute"] + pas * i for i in range(cr["matin"]["nombre"])]
    apres = [cr["apres_midi"]["debut_minute"] + pas * i for i in range(cr["apres_midi"]["nombre"])]
    jours = [date.fromisoformat(x) for x in cal[cal.est_jour_semaine == 1]["date"]]
    recs = []
    for d in jours:
        wd = d.isoweekday()
        for doc in P["medecins"]:
            if d in fermes[doc["clinique"]] or (doc["id"], d) in conges:
                continue
            if wd in doc["jours_matin"]:
                recs += [(doc["clinique"], doc["specialite"], doc["id"], d.isoformat(), m) for m in matin]
            if wd in doc["jours_apres_midi"]:
                recs += [(doc["clinique"], doc["specialite"], doc["id"], d.isoformat(), m) for m in apres]
    df = pd.DataFrame(recs, columns=["clinique", "specialite", "id_medecin", "date", "minute"])
    df["date"] = pd.to_datetime(df["date"])
    df["dt"] = df["date"] + pd.to_timedelta(df["minute"], unit="m")
    df = df.sort_values(["dt", "clinique", "specialite", "id_medecin"]).reset_index(drop=True)
    df["id_creneau"] = ["CRN-%07d" % (i + 1) for i in range(len(df))]
    return df


# ----------------------------------------------------------------------------
# Patients
# ----------------------------------------------------------------------------
class Patients:
    def __init__(self, P, rng):
        self.P = P
        self.rng = rng
        self.specs = list(P["specialites"].keys())
        self.clins = list(P["cliniques"].keys())
        N = P["patients"]["nb_max"]
        self.mask = np.zeros(N, np.uint8)
        self.home = np.zeros(N, np.int8)
        self.age = np.zeros(N, np.int8)
        self.canal = np.zeros(N, np.int8)
        self.frail = np.zeros(N)
        self.wvisit = np.zeros(N)
        self.seen = np.zeros(N, bool)
        self.n = 0

    def creer(self, k, spec_i, clin_i):
        rng, pp = self.rng, self.P["patients"]
        if k <= 0:
            return np.empty(0, np.int64)
        a, b = self.n, self.n + k
        if b > len(self.mask):
            raise RuntimeError("nb_max de patients dépassé : augmenter patients.nb_max")
        spec = self.specs[spec_i]
        age = rng.choice(5, size=k, p=pp["age_par_specialite"][spec])
        masque = np.full(k, 1 << spec_i, np.uint8)
        for autre, probs in pp["autres_specialites"].get(spec, {}).items():
            pr = np.array(probs)[age]
            masque |= ((rng.random(k) < pr) * (1 << self.specs.index(autre))).astype(np.uint8)
        home = np.full(k, clin_i, np.int64)
        ailleurs = rng.random(k) > pp["part_clinique_principale"]
        if ailleurs.any():
            home[ailleurs] = (clin_i + rng.integers(1, len(self.clins), int(ailleurs.sum()))) % len(self.clins)
        self.mask[a:b] = masque
        self.home[a:b] = home
        self.age[a:b] = age
        self.canal[a:b] = rng.choice(3, size=k, p=[pp["canal_contact"][c] for c in CANAUX_CONTACT])
        self.frail[a:b] = rng.normal(0.0, pp["ecart_type_fragilite_logit"], k)
        self.wvisit[a:b] = rng.lognormal(0.0, pp["ecart_type_poids_visite"], k)
        self.n = b
        return np.arange(a, b)

    def creer_existants(self):
        pp = self.P["patients"]
        part_c = np.array([self.P["cliniques"][c]["part_patients"] for c in self.clins])
        for s_i, s in enumerate(self.specs):
            n_s = int(round(pp["nb_existants_avant_2024"] * pp["part_specialite_existants"][s]))
            repart = self.rng.multinomial(n_s, part_c / part_c.sum())
            for c_i, k in enumerate(repart):
                ids = self.creer(int(k), s_i, c_i)
                self.seen[ids] = True


def affecter_patients(o, pool, rng, P):
    """Affecte un patient à chaque rendez-vous d'origine, jour par jour."""
    n = len(o)
    pidx = np.full(n, -1, np.int64)
    est_nouveau = np.zeros(n, bool)
    dates = o["date"].to_numpy("datetime64[D]")
    minutes = o["minute"].to_numpy()
    spec_i = o["spec_i"].to_numpy()
    clin_i = o["clin_i"].to_numpy()
    chg = np.flatnonzero(dates[1:] != dates[:-1]) + 1
    bornes = np.concatenate(([0], chg, [n]))
    p_new = np.array([P["specialites"][s]["part_nouveaux"] for s in pool.specs])
    autre_w = P["patients"]["poids_autre_clinique"]
    nsp, ncl = len(pool.specs), len(pool.clins)

    for bi in range(len(bornes) - 1):
        s0, s1 = int(bornes[bi]), int(bornes[bi + 1])
        cl, sp, mn = clin_i[s0:s1], spec_i[s0:s1], minutes[s0:s1]
        elig = [np.flatnonzero(pool.seen[:pool.n] & ((pool.mask[:pool.n] & (1 << s)) > 0)) for s in range(nsp)]
        a_creer = []
        for c in range(ncl):
            for s in range(nsp):
                rows = np.flatnonzero((cl == c) & (sp == s))
                if rows.size == 0:
                    continue
                k = rows.size
                k_new = int(rng.binomial(k, p_new[s]))
                e = elig[s]
                k_ret = k - k_new
                if k_ret > len(e):
                    k_new += k_ret - len(e)
                    k_ret = len(e)
                rows = rows[rng.permutation(k)]
                if k_ret > 0:
                    w = pool.wvisit[e] * np.where(pool.home[e] == c, 1.0, autre_w)
                    pidx[s0 + rows[:k_ret]] = rng.choice(e, size=k_ret, replace=False, p=w / w.sum())
                if k_new > 0:
                    a_creer.append((rows[k_ret:], int(c), int(s)))
        # un patient ne peut pas avoir deux rendez-vous au même instant,
        # ni deux rendez-vous de la même spécialité le même jour
        busy_t, busy_s = set(), set()
        for r in range(s1 - s0):
            p = int(pidx[s0 + r])
            if p < 0:
                continue
            if (p, int(mn[r])) in busy_t or (p, int(sp[r])) in busy_s:
                e = elig[int(sp[r])]
                ok = False
                for _ in range(40):
                    cand = int(e[rng.integers(len(e))])
                    if (cand, int(mn[r])) not in busy_t and (cand, int(sp[r])) not in busy_s:
                        pidx[s0 + r] = cand
                        p = cand
                        ok = True
                        break
                if not ok:
                    pidx[s0 + r] = -1
                    a_creer.append((np.array([r]), int(cl[r]), int(sp[r])))
                    continue
            busy_t.add((p, int(mn[r])))
            busy_s.add((p, int(sp[r])))
        for rows, c, s in a_creer:
            ids = pool.creer(len(rows), s, c)
            pidx[s0 + rows] = ids
            est_nouveau[s0 + rows] = True
            pool.seen[ids] = True
    return pidx, est_nouveau


# ----------------------------------------------------------------------------
# Modèle d'absence
# ----------------------------------------------------------------------------
def predicteur_absence(A, P, pool, cal_vac, d0):
    """Retourne (lp sans intercept, part due au rappel)."""
    E = P["effets_absence"]
    specs = list(P["specialites"].keys())
    clins = list(P["cliniques"].keys())
    lp = np.zeros(len(A))
    lp += np.array([P["cliniques"][c]["effet_logit"] for c in clins])[A["clin_i"].to_numpy()]
    lp += np.array([P["specialites"][s]["effet_logit"] for s in specs])[A["spec_i"].to_numpy()]
    bornes = np.array(E["delai_jours"]["bornes_max"])
    lp += np.array(E["delai_jours"]["effets"])[np.searchsorted(bornes, A["delai"].to_numpy(), side="left")]
    wd = A["wd"].to_numpy()
    lp += np.array([E["jour_semaine"].get(str(k), 0.0) for k in range(0, 8)])[wd]
    lp += pd.Series(A["heure"].to_numpy()).map({int(k): v for k, v in E["heure"].items()}).fillna(0.0).to_numpy()
    lp += np.array(E["mois"])[A["mois"].to_numpy() - 1]
    vac = cal_vac[(A["date"].to_numpy("datetime64[D]") - d0).astype(int)]
    lp += vac * np.array([P["specialites"][s]["effet_vacances_logit"] for s in specs])[A["spec_i"].to_numpy()]
    lp += np.array([E["tranche_age"][t] for t in TRANCHES_AGE])[A["age"].to_numpy()]
    lp += np.where(A["type_rdv"].to_numpy() == "PREMIERE_CONSULTATION", E["type_rdv"]["PREMIERE_CONSULTATION"], 0.0)
    lp += pd.Series(A["canal_resa"].to_numpy()).map(E["canal_reservation"]).to_numpy()
    lp += A["fragilite"].to_numpy()
    lp += E["tendance_par_mois"] * ((A["annee"].to_numpy() - 2024) * 12 + A["mois"].to_numpy() - 1)
    for ev in P["evenements"]:
        if ev["type"] == "effet_absence":
            lp += np.where(A["date"].to_numpy("datetime64[D]") == np.datetime64(ev["date"]), ev["effet_logit"], 0.0)
    rappel = pd.Series(A["rappel"].to_numpy()).map(E["rappel"]).to_numpy()
    return lp + rappel, rappel


def calibrer_intercept(lp_cible, cible):
    lo, hi = -8.0, 4.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if sigmoid(mid + lp_cible).mean() < cible:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ----------------------------------------------------------------------------
# Anomalies de qualité
# ----------------------------------------------------------------------------
def injecter_anomalies(propre, P, rng, fermes_union):
    taux = P["anomalies"]
    n = len(propre)
    brut = propre.copy().reset_index(drop=True)
    brut["_ord"] = np.arange(n, dtype=float)
    cat = []
    utilises = set()

    def tirer(k, candidats):
        candidats = [i for i in candidats if i not in utilises]
        k = min(k, len(candidats))
        choisis = list(rng.choice(candidats, size=k, replace=False)) if k > 0 else []
        utilises.update(int(i) for i in choisis)
        return [int(i) for i in choisis]

    def noter(type_, idx, col, avant, apres, regle):
        cat.append({"type_anomalie": type_, "id_rendez_vous": brut.at[idx, "id_rendez_vous"],
                    "colonne": col, "valeur_avant": avant, "valeur_apres": apres, "regle_detection": regle})

    tous = list(range(n))
    # 1. Conflit patient : même patient, même instant, deux cliniques
    k = int(round(taux["CONFLIT_PATIENT"] * n))
    par_dt = {}
    actifs = ~brut["statut"].isin(STATUTS_ANNULATION)
    for i in np.flatnonzero(actifs.to_numpy()):
        par_dt.setdefault(brut.at[i, "date_heure_rendez_vous"], []).append(int(i))
    paires = []
    for dt_, lst in par_dt.items():
        cl = {}
        for i in lst:
            cl.setdefault(brut.at[i, "clinique"], i)
        if len(cl) >= 2:
            ids = list(cl.values())
            paires.append((ids[0], ids[1]))
    rng.shuffle(paires)
    for a, b in paires[:max(k, 0)]:
        if a in utilises or b in utilises:
            continue
        utilises.update([a, b])
        avant = brut.at[b, "id_patient_fictif"]
        brut.at[b, "id_patient_fictif"] = brut.at[a, "id_patient_fictif"]
        noter("CONFLIT_PATIENT", b, "id_patient_fictif", avant, brut.at[b, "id_patient_fictif"],
              "Un même patient ne peut pas avoir deux rendez-vous au même instant")

    # 2. Statut manquant
    for i in tirer(int(round(taux["STATUT_MANQUANT"] * n)), tous):
        noter("STATUT_MANQUANT", i, "statut", brut.at[i, "statut"], "", "statut non vide et dans la liste des 5 statuts validés")
        brut.at[i, "statut"] = ""

    # 3. Réservation postérieure au rendez-vous
    for i in tirer(int(round(taux["RESERVATION_APRES_RDV"] * n)), tous):
        d_rdv = pd.Timestamp(brut.at[i, "date_heure_rendez_vous"][:10])
        nouv = (d_rdv + pd.Timedelta(days=int(rng.integers(1, 6)))).strftime("%Y-%m-%d")
        noter("RESERVATION_APRES_RDV", i, "date_reservation", brut.at[i, "date_reservation"], nouv,
              "date_reservation <= date du rendez-vous")
        brut.at[i, "date_reservation"] = nouv

    # 4. Statut incohérent avec les dates d'annulation (TARDIF <-> ANTICIPE)
    cand = [i for i in tous if brut.at[i, "statut"] in ("ANNULE_PATIENT_TARDIF", "ANNULE_PATIENT_ANTICIPE")]
    for i in tirer(int(round(taux["STATUT_INCOHERENT_DATES"] * n)), cand):
        avant = brut.at[i, "statut"]
        apres = "ANNULE_PATIENT_ANTICIPE" if avant == "ANNULE_PATIENT_TARDIF" else "ANNULE_PATIENT_TARDIF"
        noter("STATUT_INCOHERENT_DATES", i, "statut", avant, apres,
              "statut cohérent avec l'écart (rendez-vous - annulation) : < 48 h = TARDIF, >= 48 h = ANTICIPE")
        brut.at[i, "statut"] = apres

    # 5. Orthographe de la clinique
    for i in tirer(int(round(taux["CLINIQUE_ORTHOGRAPHE"] * n)), tous):
        avant = brut.at[i, "clinique"]
        variantes = [avant.lower(), avant.replace("_", " "), avant + " ", avant.upper()]
        apres = variantes[int(rng.integers(len(variantes)))]
        noter("CLINIQUE_ORTHOGRAPHE", i, "clinique", avant, apres, "clinique appartient à la liste de dim_clinique")
        brut.at[i, "clinique"] = apres

    # 6. Rendez-vous un jour où LA clinique de la ligne est fermée (férié ou fermeture), après la réservation
    cand = [i for i in tous if brut.at[i, "statut"] in ("HONORE", "ABSENT")]
    cible = int(round(taux["RDV_JOUR_FERME"] * n))
    fait = 0
    for i in rng.permutation(cand):
        i = int(i)
        if fait >= cible:
            break
        if i in utilises:
            continue
        dispo = sorted(d for d in fermes_union.get(propre.at[i, "clinique"], [])
                       if d.isoformat() >= brut.at[i, "date_reservation"])
        if not dispo:
            continue
        avant = brut.at[i, "date_heure_rendez_vous"]
        apres = dispo[int(rng.integers(len(dispo)))].isoformat() + avant[10:]
        utilises.add(i)
        noter("RDV_JOUR_FERME", i, "date_heure_rendez_vous", avant, apres,
              "aucun rendez-vous un jour férié ou pendant une fermeture de la clinique")
        brut.at[i, "date_heure_rendez_vous"] = apres
        fait += 1

    # 7. Annulation renseignée sur un rendez-vous honoré
    cand = [i for i in tous if brut.at[i, "statut"] == "HONORE"]
    for i in tirer(int(round(taux["ANNULATION_SUR_HONORE"] * n)), cand):
        t = pd.Timestamp(propre.at[i, "date_heure_rendez_vous"])
        apres = (t - pd.Timedelta(days=int(rng.integers(1, 6)))).strftime("%Y-%m-%d 10:00")
        noter("ANNULATION_SUR_HONORE", i, "date_heure_annulation", "", apres,
              "date_heure_annulation vide si statut HONORE ou ABSENT")
        brut.at[i, "date_heure_annulation"] = apres

    # 8. Format de l'identifiant patient
    for i in tirer(int(round(taux["FORMAT_ID_PATIENT"] * n)), tous):
        avant = brut.at[i, "id_patient_fictif"]
        variantes = [avant.lower(), "PAT_" + avant[4:], "PAT" + avant[4:]]
        if avant[4] == "0":
            variantes.append("PAT-" + str(int(avant[4:])))
        apres = variantes[int(rng.integers(len(variantes)))]
        noter("FORMAT_ID_PATIENT", i, "id_patient_fictif", avant, apres, "format PAT-NNNNN (5 chiffres, majuscules)")
        brut.at[i, "id_patient_fictif"] = apres

    # 9. Doublons exacts (en dernier, copie de lignes saines)
    cand = [i for i in tous if i not in utilises]
    dup_idx = tirer(int(round(taux["DOUBLON_EXACT"] * n)), cand)
    copies = brut.loc[dup_idx].copy()
    copies["_ord"] = copies["_ord"] + 0.5
    for i in dup_idx:
        noter("DOUBLON_EXACT", i, "(ligne entière)", "1 ligne", "2 lignes identiques", "id_rendez_vous unique")
    brut = pd.concat([brut, copies], ignore_index=True).sort_values("_ord", kind="stable").drop(columns="_ord")
    brut = brut.reset_index(drop=True)
    catalogue = pd.DataFrame(cat)
    catalogue.insert(0, "id_anomalie", ["ANO-%04d" % (i + 1) for i in range(len(catalogue))])
    return brut, catalogue


# ----------------------------------------------------------------------------
# Pipeline principal
# ----------------------------------------------------------------------------
def generer(P, sortie):
    rng = np.random.default_rng(P["meta"]["graine_aleatoire"])
    os.makedirs(os.path.join(sortie, "verite_terrain"), exist_ok=True)
    specs = list(P["specialites"].keys())
    clins = list(P["cliniques"].keys())
    d0 = np.datetime64(P["periode"]["debut"])

    # -- calendrier, fermetures, congés, créneaux
    cal = construire_calendrier(P)
    fermetures = construire_fermetures(P)
    fermes = jours_fermes_par_clinique(P, cal, fermetures)
    conges_df, conges = construire_conges(rng, P, cal)
    slots = construire_creneaux(P, cal, fermes, conges)
    cal_vac = cal["est_vacances_scolaires"].to_numpy().astype(float)
    print("créneaux ouverts :", len(slots))

    # -- décision de réservation de chaque créneau
    slots["spec_i"] = slots["specialite"].map({s: i for i, s in enumerate(specs)}).to_numpy()
    slots["clin_i"] = slots["clinique"].map({c: i for i, c in enumerate(clins)}).to_numpy()
    wd = slots["dt"].dt.dayofweek.to_numpy() + 1
    mois = slots["dt"].dt.month.to_numpy()
    annee = slots["dt"].dt.year.to_numpy()
    heure = slots["dt"].dt.hour.to_numpy()
    D = P["demande"]
    f_spec = np.array([P["specialites"][s]["remplissage_base"] for s in specs])[slots["spec_i"].to_numpy()]
    f_wd = np.array([D["facteur_jour_semaine"].get(str(k), 1.0) for k in range(0, 8)])[wd]
    f_mois = np.array(D["facteur_mois"])[mois - 1]
    f_sm = np.ones(len(slots))
    for i, s in enumerate(specs):
        fm = P["specialites"][s].get("facteur_mois")
        if fm:
            m = slots["spec_i"].to_numpy() == i
            f_sm[m] = np.array(fm)[mois[m] - 1]
    f_h = pd.Series(heure).map({int(k): v for k, v in D["facteur_heure"].items()}).fillna(1.0).to_numpy()
    croiss = np.where(annee >= 2025, D["croissance_2025"], 1.0)
    p_book = np.clip(f_spec * f_wd * f_mois * f_sm * f_h * croiss, 0.0, 0.985)
    reserve = rng.random(len(slots)) < p_book
    slots["slot_i"] = np.arange(len(slots))
    o = slots[reserve].copy().reset_index(drop=True)
    n = len(o)
    print("créneaux réservés :", n, "(%.1f %%)" % (100 * n / len(slots)))

    # -- délais, date et canal de réservation
    delai = np.zeros(n, np.int64)
    for i, s in enumerate(specs):
        m = o["spec_i"].to_numpy() == i
        delai[m] = tirer_delais(rng, P["specialites"][s]["delai_moyen_jours"], P["specialites"][s]["delai_max_jours"], int(m.sum()))
    o["delai"] = delai
    o["date_res"] = o["date"] - pd.to_timedelta(delai, unit="D")
    week_end = o["date_res"].dt.dayofweek.to_numpy() >= 5
    cr = D["canal_reservation"]
    canal = rng.choice(CANAUX_RESA, size=n, p=[cr[c] for c in CANAUX_RESA])
    o["canal_resa"] = np.where(week_end, "EN_LIGNE", canal)

    # -- patients
    pool = Patients(P, rng)
    pool.creer_existants()
    pidx, est_nouveau = affecter_patients(o, pool, rng, P)
    o["patient"] = pidx
    o["type_rdv"] = np.where(est_nouveau, "PREMIERE_CONSULTATION", "SUIVI")
    print("patients créés :", pool.n, "(dont existants avant 2024 :", P["patients"]["nb_existants_avant_2024"], ")")

    # -- issues : rappels, annulations
    T_min = (o["dt"].to_numpy("datetime64[m]")).astype(np.int64)
    res_min9 = o["date_res"].to_numpy("datetime64[m]").astype(np.int64) + 540  # réservation vers 9 h
    date_rdv_D = o["date"].to_numpy("datetime64[D]")
    max_h = (T_min - res_min9).astype(float)
    delai_a = o["delai"].to_numpy()
    age_o = pool.age[pidx]
    canal_contact = np.array(CANAUX_CONTACT)[pool.canal[pidx]]

    debut_prog = np.array([np.datetime64(P["cliniques"][c]["date_debut_rappels_sms"] or "2100-01-01") for c in clins])
    prog_actif = date_rdv_D >= debut_prog[o["clin_i"].to_numpy()]
    R = P["rappels"]
    prevu = np.where(prog_actif & (delai_a >= R["delai_min_jours"]) & (canal_contact != "AUCUN")
                     & (rng.random(n) < R["probabilite_envoi"]), canal_contact, "AUCUN")

    AN = P["annulations"]
    pc = AN["clinique"]
    p_clin = np.where(delai_a >= 2, pc["proba_delai_2j_et_plus"], pc["proba_delai_court"]).astype(float)
    h_clin = rng.uniform(pc["fenetre_minutes"][0], pc["fenetre_minutes"][1], n)
    sans_reattrib = np.zeros(n, bool)
    clin_arr = o["clinique"].to_numpy()
    med_arr = o["id_medecin"].to_numpy()
    for ev in P["evenements"]:
        if ev["type"] != "annulation_clinique":
            continue
        cond = (date_rdv_D >= np.datetime64(ev["debut"])) & (date_rdv_D <= np.datetime64(ev["fin"]))
        if "clinique" in ev:
            cond &= clin_arr == ev["clinique"]
        if "id_medecin" in ev:
            cond &= med_arr == ev["id_medecin"]
        p_clin = np.where(cond, ev["proba"], p_clin)
        h_clin = np.where(cond, rng.uniform(ev["fenetre_minutes"][0], ev["fenetre_minutes"][1], n), h_clin)
        if not ev.get("reattribution", True):
            sans_reattrib |= cond
    est_clin = rng.random(n) < p_clin

    pp = AN["patient"]
    mult_age = np.array([pp["multiplicateur_age"][t] for t in TRANCHES_AGE])[age_o]
    p_pat = (pp["base"] + pp["par_jour_de_delai"] * np.minimum(delai_a, pp["plafond_jours"])) * mult_age
    est_pat = (~est_clin) & (rng.random(n) < p_pat)
    tardive = rng.random(n) < pp["part_tardive"]
    h_pat = np.where(tardive, rng.uniform(5, SEUIL_TARDIF_MIN, n),
                     SEUIL_TARDIF_MIN + rng.exponential(pp["moyenne_anticipee_heures"] * 60, n))

    ar = R["annulation_reactive"]
    p_react = np.where(prevu == "SMS", ar["SMS"], np.where(prevu == "EMAIL", ar["EMAIL"], 0.0))
    est_react = (~est_clin) & (~est_pat) & (rng.random(n) < p_react)
    h_react = rng.uniform(ar["fenetre_minutes"][0], ar["fenetre_minutes"][1], n)

    H = np.where(est_clin, h_clin, np.where(est_pat, h_pat, h_react))
    H = np.where(H > max_h, max_h * rng.uniform(0.15, 0.95, n), H)
    H = np.maximum(np.floor(H), 1).astype(np.int64)
    annule = (est_clin | est_pat | est_react) & (max_h >= 60)
    annule_min = np.where(annule, T_min - H, -1)
    H = np.where(annule, H, 0)
    statut_pre = np.full(n, "", dtype=object)
    statut_pre[annule & est_clin] = "ANNULE_CLINIQUE"
    pat_like = annule & ~est_clin
    statut_pre[pat_like & (H < SEUIL_TARDIF_MIN)] = "ANNULE_PATIENT_TARDIF"
    statut_pre[pat_like & (H >= SEUIL_TARDIF_MIN)] = "ANNULE_PATIENT_ANTICIPE"
    rappel = np.where(annule & (H > RAPPEL_MIN_AVANT), "AUCUN", prevu)

    # -- ré-attribution des créneaux annulés
    RE = P["reattribution"]
    Hh = H / 60.0
    p_ref = np.where(est_clin,
                     np.where(Hh >= 168, RE["clinique_7j_ou_plus"], RE["clinique_moins_7j"]),
                     np.where(Hh >= 168, RE["patient_7j_ou_plus"], np.where(Hh >= 48, RE["patient_2_a_7j"], RE["patient_moins_2j"])))
    p_ref = np.where(sans_reattrib, 0.0, p_ref)
    refill = annule & (rng.random(n) < p_ref)
    src = np.flatnonzero(refill)
    frac = rng.beta(RE["beta_a"], RE["beta_b"], len(src))
    b_min = annule_min[src] + np.floor((T_min[src] - annule_min[src]) * frac).astype(np.int64)
    b_min = np.minimum(np.maximum(b_min, annule_min[src]), T_min[src] - 15)
    date_res_ref = b_min.astype("datetime64[m]").astype("datetime64[D]")
    delai_ref = (date_rdv_D[src] - date_res_ref).astype(np.int64)

    # patients des ré-attributions : patients déjà connus, sans conflit
    busy = set(zip(pidx.tolist(), T_min.tolist()))
    pools = {}
    for c in range(len(clins)):
        for s in range(len(specs)):
            e = np.flatnonzero(pool.seen[:pool.n] & ((pool.mask[:pool.n] & (1 << s)) > 0))
            w = pool.wvisit[e] * np.where(pool.home[e] == c, 1.0, P["patients"]["poids_autre_clinique"])
            pools[(c, s)] = (e, np.cumsum(w / w.sum()))
    # première date de rendez-vous de chaque patient (pour ne pas "ressusciter" un patient avant son premier rdv)
    premiere = np.full(pool.n, np.iinfo(np.int64).max, np.int64)
    np.minimum.at(premiere, pidx, T_min)
    pidx_ref = np.full(len(src), -1, np.int64)
    for j, i in enumerate(src):
        e, cum = pools[(int(o["clin_i"].iat[i]), int(o["spec_i"].iat[i]))]
        for _ in range(60):
            cand = int(e[min(np.searchsorted(cum, rng.random()), len(e) - 1)])
            if premiere[cand] < T_min[i] and (cand, int(T_min[i])) not in busy:
                pidx_ref[j] = cand
                busy.add((cand, int(T_min[i])))
                break
    garde = pidx_ref >= 0
    src, b_min, date_res_ref, delai_ref, pidx_ref = src[garde], b_min[garde], date_res_ref[garde], delai_ref[garde], pidx_ref[garde]
    print("créneaux ré-attribués :", len(src))

    # -- tableau de tous les rendez-vous (originaux + ré-attributions)
    def base(df_slots, pat, dres, delai_, canal_, typ, rap, statut, annule_min_, est_re, orig_key, remp_key):
        return pd.DataFrame({
            "slot_i": df_slots["slot_i"].to_numpy(),
            "clinique": df_slots["clinique"].to_numpy(),
            "specialite": df_slots["specialite"].to_numpy(),
            "id_medecin": df_slots["id_medecin"].to_numpy(),
            "clin_i": df_slots["clin_i"].to_numpy(),
            "spec_i": df_slots["spec_i"].to_numpy(),
            "date": df_slots["date"].to_numpy("datetime64[ns]"),
            "minute": df_slots["minute"].to_numpy(),
            "dt_min": df_slots["dt"].to_numpy("datetime64[m]").astype(np.int64),
            "patient": pat,
            "date_res": dres,
            "delai": delai_,
            "canal_resa": canal_,
            "type_rdv": typ,
            "rappel": rap,
            "statut": statut,
            "annule_min": annule_min_,
            "est_reattribution": est_re,
            "orig_key": orig_key,
            "remp_key": remp_key,
        })

    orig = base(o, pidx, o["date_res"].to_numpy("datetime64[ns]"), delai_a, o["canal_resa"].to_numpy(),
                o["type_rdv"].to_numpy(), rappel, statut_pre, annule_min, 0, np.arange(n), -1)
    sl = o.iloc[src]
    we2 = pd.to_datetime(date_res_ref).dayofweek >= 5
    canal_ref = np.where(we2, "EN_LIGNE", rng.choice(CANAUX_RESA, size=len(src), p=[cr[c] for c in CANAUX_RESA]))
    cd_ref = np.array(CANAUX_CONTACT)[pool.canal[pidx_ref]]
    prevu_ref = np.where(prog_actif[src] & (delai_ref >= R["delai_min_jours"]) & (cd_ref != "AUCUN")
                         & (rng.random(len(src)) < R["probabilite_envoi"]), cd_ref, "AUCUN")
    refs = base(sl, pidx_ref, date_res_ref.astype("datetime64[ns]"), delai_ref, canal_ref,
                np.full(len(src), "SUIVI", dtype=object), prevu_ref, np.full(len(src), "", dtype=object),
                np.full(len(src), -1, np.int64), 1, np.full(len(src), -1), src)
    A = pd.concat([orig, refs], ignore_index=True)
    A["annee"] = pd.to_datetime(A["date"]).dt.year.to_numpy()
    A["mois"] = pd.to_datetime(A["date"]).dt.month.to_numpy()
    A["wd"] = pd.to_datetime(A["date"]).dt.dayofweek.to_numpy() + 1
    A["heure"] = A["minute"].to_numpy() // 60
    A["age"] = pool.age[A["patient"].to_numpy()]
    A["fragilite"] = pool.frail[A["patient"].to_numpy()]

    # -- absences : intercept calibré sur 2024
    decide = (A["statut"] == "").to_numpy()
    lp, rappel_part = predicteur_absence(A, P, pool, cal_vac, d0)
    cible_2024 = decide & (A["annee"].to_numpy() == 2024)
    b0 = calibrer_intercept(lp[cible_2024], P["effets_absence"]["taux_absence_cible_2024"])
    p_reel = sigmoid(b0 + lp)
    p_sans = sigmoid(b0 + lp - rappel_part)
    absent = rng.random(len(A)) < p_reel
    A.loc[decide, "statut"] = np.where(absent[decide], "ABSENT", "HONORE")
    print("intercept calibré : %.4f" % b0)

    # -- propensions stockées AVANT le tri (sinon elles se décaleraient)
    A["p_reel"] = np.where(decide, p_reel, np.nan)
    A["p_sans_rappel"] = np.where(decide, p_sans, np.nan)
    A["decide"] = decide

    # -- tri et identifiants
    A = A.sort_values(["dt_min", "clinique", "specialite", "id_medecin", "est_reattribution"], kind="stable").reset_index(drop=True)
    A["id_rendez_vous"] = ["RDV-%07d" % (i + 1) for i in range(len(A))]
    cle_vers_id = dict(zip(A.loc[A["est_reattribution"] == 0, "orig_key"].tolist(),
                           A.loc[A["est_reattribution"] == 0, "id_rendez_vous"].tolist()))
    A["id_rdv_remplace"] = [cle_vers_id.get(int(k), "") if r == 1 else "" for k, r in zip(A["remp_key"], A["est_reattribution"])]
    A["id_creneau"] = slots["id_creneau"].to_numpy()[A["slot_i"].to_numpy()]
    A["id_patient_fictif"] = ["PAT-%05d" % (p + 1) for p in A["patient"]]

    propre = pd.DataFrame({
        "id_rendez_vous": A["id_rendez_vous"],
        "id_creneau": A["id_creneau"],
        "id_patient_fictif": A["id_patient_fictif"],
        "clinique": A["clinique"],
        "specialite": A["specialite"],
        "id_medecin": A["id_medecin"],
        "date_reservation": fmt_date(A["date_res"].to_numpy()),
        "canal_reservation": A["canal_resa"],
        "date_heure_rendez_vous": fmt_dt(A["dt_min"].to_numpy()),
        "type_rdv": A["type_rdv"],
        "rappel_envoye": A["rappel"],
        "date_heure_annulation": fmt_dt(A["annule_min"].to_numpy()),
        "statut": A["statut"],
        "est_reattribution": A["est_reattribution"].astype(int),
        "id_rdv_remplace": A["id_rdv_remplace"],
    })

    # -- anomalies
    d_deb, d_fin = date.fromisoformat(P["periode"]["debut"]), date.fromisoformat(P["periode"]["fin"])
    fermes_union = {c: {d for d in fermes[c] if d_deb <= d <= d_fin} for c in clins}
    brut, catalogue = injecter_anomalies(propre, P, rng, fermes_union)

    # -- dimensions
    dim_cl = pd.DataFrame([{"clinique": c, "zone_scolaire": P["periode"]["zone_scolaire"],
                            "date_debut_rappels_sms": P["cliniques"][c]["date_debut_rappels_sms"] or ""} for c in clins])
    dim_sp = pd.DataFrame([{"specialite": s, "duree_creneau_min": P["creneaux"]["duree_min"],
                            "tarif_moyen_hypothese_eur": P["specialites"][s]["tarif_moyen_hypothese_eur"]} for s in specs])
    dim_md = pd.DataFrame([{"id_medecin": m["id"], "clinique": m["clinique"], "specialite": m["specialite"]} for m in P["medecins"]])
    vus = np.unique(A["patient"].to_numpy())
    dim_pa = pd.DataFrame({
        "id_patient_fictif": ["PAT-%05d" % (p + 1) for p in vus],
        "tranche_age": np.array(TRANCHES_AGE)[pool.age[vus]],
        "clinique_principale": np.array(clins)[pool.home[vus]],
        "canal_contact": np.array(CANAUX_CONTACT)[pool.canal[vus]],
    })
    cre = pd.DataFrame({
        "id_creneau": slots["id_creneau"], "clinique": slots["clinique"], "specialite": slots["specialite"],
        "id_medecin": slots["id_medecin"], "date_heure_creneau": fmt_dt(slots["dt"].to_numpy("datetime64[m]").astype(np.int64)),
    })

    # -- vérité terrain
    prop = pd.DataFrame({"id_rendez_vous": A["id_rendez_vous"], "p_absence_reelle": A["p_reel"].round(5),
                         "p_absence_sans_rappel": A["p_sans_rappel"].round(5)})
    fragil = pd.DataFrame({"id_patient_fictif": dim_pa["id_patient_fictif"], "fragilite_logit": pool.frail[vus].round(4)})
    vrais = calculer_effets_vrais(A, P, b0)

    # -- écriture
    def csv(df, nom, sous=""):
        chemin = os.path.join(sortie, sous, nom)
        df.to_csv(chemin, index=False, encoding="utf-8-sig", lineterminator="\n")

    csv(brut, "fact_rendez_vous.csv")
    csv(cre, "creneaux_ouverts.csv")
    csv(dim_cl, "dim_clinique.csv")
    csv(dim_sp, "dim_specialite.csv")
    csv(dim_md, "dim_medecin.csv")
    csv(dim_pa, "dim_patient.csv")
    csv(cal, "dim_calendrier.csv")
    csv(fermetures, "fermetures_cliniques.csv")
    csv(conges_df, "conges_medecins.csv")
    csv(catalogue, "catalogue_anomalies.csv")
    csv(propre, "fact_rendez_vous_propre.csv", "verite_terrain")
    csv(prop, "propensions_absence.csv", "verite_terrain")
    csv(fragil, "fragilite_patients.csv", "verite_terrain")
    with open(os.path.join(sortie, "verite_terrain", "effets_vrais.json"), "w", encoding="utf-8") as f:
        json.dump(vrais, f, ensure_ascii=False, indent=2)
    with open(os.path.join(sortie, "verite_terrain", "parametres_simulation.json"), "w", encoding="utf-8") as f:
        json.dump(P, f, ensure_ascii=False, indent=2)
    print("lignes brutes : %d | lignes propres : %d | anomalies cataloguées : %d" % (len(brut), len(propre), len(catalogue)))
    return propre, brut, catalogue, vrais


def calculer_effets_vrais(A, P, b0):
    """Effets réels du rappel (par construction) et taux observés, pour vérifier une analyse."""
    clins = list(P["cliniques"].keys())
    d = A[A["decide"]].copy()
    d["ecart"] = d["p_reel"] - d["p_sans_rappel"]
    out = {"intercept_calibre": round(float(b0), 5),
           "note": "ITT = effet moyen du programme sur la probabilité d'absence de tous les rendez-vous de la clinique après son démarrage ; "
                   "ATT = effet moyen sur les seuls rendez-vous réellement rappelés. Valeurs en points de probabilité (négatif = moins d'absences).",
           "effets_rappel": {}, "taux_observes": {}}
    for c in clins:
        deb = P["cliniques"][c]["date_debut_rappels_sms"]
        if not deb:
            continue
        sel = d[(d["clinique"] == c) & (d["date"] >= pd.Timestamp(deb))]
        rap = sel[sel["rappel"] != "AUCUN"]
        out["effets_rappel"][c] = {
            "date_debut": deb,
            "ITT_points": round(float(sel["ecart"].mean()) * 100, 3),
            "ATT_points": round(float(rap["ecart"].mean()) * 100, 3),
            "part_rdv_rappeles": round(float((sel["rappel"] != "AUCUN").mean()), 4),
        }
    for (c, a), g in d.groupby(["clinique", "annee"]):
        out["taux_observes"].setdefault(c, {})[int(a)] = round(float((g["statut"] == "ABSENT").mean()), 5)
    return out


def main():
    ap = argparse.ArgumentParser(description="Génère le jeu de données synthétique v2 (Clinique des Tilleuls)")
    ap.add_argument("--params", default="parametres_simulation.json")
    ap.add_argument("--sortie", default="donnees_v2")
    a = ap.parse_args()
    with open(a.params, encoding="utf-8") as f:
        P = json.load(f)
    generer(P, a.sortie)


if __name__ == "__main__":
    main()
