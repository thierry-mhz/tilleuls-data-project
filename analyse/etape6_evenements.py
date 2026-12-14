# -*- coding: utf-8 -*-
"""
Étape 6 - Y a-t-il des jours ou des périodes "atypiques" ? Faut-il les garder dans les KPI ? (question 5 du README)

Ce que fait ce script (et ce qu'il NE fait PAS) :
  - il cherche des jours où la clinique (ou un médecin) a annulé BEAUCOUP plus que d'habitude  -> test statistique
  - il cherche des jours où les absences patients s'écartent de ce que le modèle attendait      -> écart attendu/observé
  - il regroupe les jours voisins en "épisodes" et les chiffre (excès, réattribution, recette hypothétique perdue,
    KPI avec / sans l'épisode)
  - il écrit un BROUILLON de la liste d'événements à valider (q5_episodes_candidats.csv)
  Les données disent QUAND et COMBIEN. Elles ne disent PAS POURQUOI : la cause reste "à confirmer avec la clinique".
  La décision (garder / exclure des KPI) est à TOI, dans dbt_tilleuls/seeds/evenements_valides.csv.

Produit dans analyse/sorties/ :
  q5_jours_suspects_annulations.csv   : jours (clinique x jour, médecin x jour) avec un excès d'annulations clinique
  q5_jours_suspects_absences.csv      : jours dont le nombre d'absences s'écarte de l'attendu
  q5_episodes.csv                     : épisodes chiffrés (une ligne par épisode)
  q5_episodes_kpi_avec_sans.csv       : KPI du périmètre concerné, avec et sans l'épisode
  q5_episodes_candidats.csv           : brouillon pour dbt (traitement_kpi = A_DECIDER, à compléter)
  q5_annulations_par_jour.png, q5_absences_ecart_attendu.png
  rapport_etape6.md

Usage :  python analyse/etape6_evenements.py
"""
import sys
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats

warnings.filterwarnings("ignore")
RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "ingestion"))
from connexion import se_connecter  # noqa: E402

SORTIES = Path(__file__).resolve().parent / "sorties"
SORTIES.mkdir(exist_ok=True)
BLEU, GRIS, ROUGE, ORANGE = "#2a6f97", "#8d99ae", "#c1121f", "#e07a1f"

# ---- réglages (modifiables, et à justifier dans tes conclusions) -------------------------------------------------
FDR = 0.01              # on accepte ~1 fausse alerte pour 100 alertes (correction de Benjamini-Hochberg)
MIN_ANNULATIONS = 3     # il faut au moins 3 annulations clinique pour parler d'excès
TOLERANCE_JOURS = 1     # deux jours flaggés sont du même épisode s'il y a au plus 1 jour d'activité "normal" entre eux
SEUIL_CLINIQUE = 0.80   # un épisode est "clinique entière" si >= 80 % des médecins actifs y sont touchés
ATTENDU_MIN = 5         # pour tester les absences d'un jour, il faut au moins 5 absences attendues


# %% ---------------------------------------------------------------- 1. Lecture
def lire(requete):
    with se_connecter() as conn, conn.cursor() as cur:
        cur.execute(requete)
        colonnes = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=colonnes)


def md_table(df, formats=None):
    formats = formats or {}
    if df.empty:
        return "_(aucune ligne)_"
    lignes = ["| " + " | ".join(df.columns) + " |", "|" + "|".join("---" for _ in df.columns) + "|"]
    for _, r in df.astype(object).iterrows():
        cases = []
        for c in df.columns:
            v = r[c]
            cases.append(formats[c].format(v) if c in formats and pd.notna(v) else ("" if pd.isna(v) else str(v)))
        lignes.append("| " + " | ".join(cases) + " |")
    return "\n".join(lignes)


court = lambda c: c.replace("Clinique_Tilleuls_", "")  # noqa: E731

rdv = lire("""select id_rendez_vous, clinique, specialite, id_medecin, date_rdv, statut, est_reattribue,
                     est_creneau_perdu, est_creneau_perdu_net, tarif_moyen_hypothese_eur
              from marts.fct_rendez_vous""")
rdv["date_rdv"] = pd.to_datetime(rdv["date_rdv"])
for c in ["est_reattribue", "est_creneau_perdu", "est_creneau_perdu_net"]:
    rdv[c] = pd.to_numeric(rdv[c]).astype(int)
rdv["tarif_moyen_hypothese_eur"] = pd.to_numeric(rdv["tarif_moyen_hypothese_eur"])
rdv["est_annule_clinique"] = (rdv["statut"] == "ANNULE_CLINIQUE").astype(int)

cren = lire("select id_creneau, clinique, specialite, id_medecin, date_creneau, issue_finale from marts.fct_creneaux")
cren["date_creneau"] = pd.to_datetime(cren["date_creneau"])

ab = lire("select * from marts.mart_analyse_rdv")
for c in ["annee", "mois", "jour_semaine", "heure_rdv", "est_absent"]:
    ab[c] = pd.to_numeric(ab[c]).astype(int)
ab["date_rdv"] = pd.to_datetime(ab["date_rdv"])
ab["annee_mois"] = ab["date_rdv"].dt.to_period("M").astype(str)

medecins = lire("select id_medecin, clinique, specialite from marts.dim_medecin")
print(f"{len(rdv):,} rendez-vous, {len(cren):,} créneaux, {rdv['date_rdv'].nunique()} jours d'activité.")


# %% ---------------------------------------------------------------- 2. Outils
def benjamini_hochberg(p):
    """Renvoie les p-values corrigées (q-values) : on garde celles <= FDR."""
    p = np.asarray(p, dtype=float)
    n = len(p)
    ordre = np.argsort(p)
    q = np.empty(n)
    q[ordre] = np.minimum.accumulate((p[ordre] * n / np.arange(1, n + 1))[::-1])[::-1]
    return np.minimum(q, 1.0)


def episodes_de(jours, jours_actifs, tolerance=TOLERANCE_JOURS):
    """Regroupe des dates flaggées en épisodes. On compte en JOURS D'ACTIVITE (un médecin qui travaille du mardi au jeudi n'a pas de
    "jour manquant" le week-end) : deux dates sont du même épisode s'il y a au plus `tolerance` jour(s) d'activité normal(aux) entre elles."""
    actifs = sorted(pd.to_datetime(pd.Series(jours_actifs)).unique())
    rang = {pd.Timestamp(d): i for i, d in enumerate(actifs)}
    jours = sorted(pd.Timestamp(j) for j in pd.to_datetime(pd.Series(jours)).unique())
    groupes, courant = [], []
    for j in jours:
        if courant and rang[j] - rang[courant[-1]] - 1 > tolerance:
            groupes.append(courant)
            courant = []
        courant.append(j)
    if courant:
        groupes.append(courant)
    return groupes


# %% ---------------------------------------------------------------- 3. Annulations décidées par la clinique
# Idée : en temps normal, ~1 à 1,5 % des rendez-vous sont annulés par la clinique, au hasard. Si un jour on en voit 40 %, ce n'est pas
# le hasard. Test : "sur n rendez-vous prévus ce jour-là, avec une proba normale p0 d'annulation, quelle est la chance de voir
# k annulations ou plus ?" (loi binomiale). Beaucoup de jours testés => on corrige (FDR) pour ne pas crier au loup.
def taux_normal(d, cle):
    """Taux 'normal' par clinique : on retire les jours déjà très suspects (>=3 annulations ET >= 10 % du jour), puis on recalcule."""
    g = d.groupby([cle, "date_rdv"]).agg(n=("id_rendez_vous", "size"), k=("est_annule_clinique", "sum")).reset_index()
    ok = g[~((g["k"] >= MIN_ANNULATIONS) & (g["k"] / g["n"] >= 0.10))]
    return ok.groupby(cle).apply(lambda x: x["k"].sum() / x["n"].sum())


def tester(d, cle):
    p0 = taux_normal(d, cle)
    g = d.groupby([cle, "date_rdv"]).agg(n_rdv=("id_rendez_vous", "size"), n_annule_clinique=("est_annule_clinique", "sum")).reset_index()
    g["taux_normal_pct"] = 100 * g[cle].map(p0)
    g["attendu"] = g["n_rdv"] * g[cle].map(p0)
    g["taux_jour_pct"] = 100 * g["n_annule_clinique"] / g["n_rdv"]
    g["p_value"] = stats.binom.sf(g["n_annule_clinique"] - 1, g["n_rdv"], g[cle].map(p0))
    g["q_value"] = benjamini_hochberg(g["p_value"])
    g["suspect"] = (g["q_value"] <= FDR) & (g["n_annule_clinique"] >= MIN_ANNULATIONS)
    return g, p0


g_cli, p0_cli = tester(rdv, "clinique")
g_med, p0_med = tester(rdv, "id_medecin")
print("Taux normal d'annulation clinique : " + ", ".join(f"{court(c)} {100 * p:.2f} %" for c, p in p0_cli.items()))
print(f"Jours suspects : {int(g_cli['suspect'].sum())} (clinique x jour), {int(g_med['suspect'].sum())} (médecin x jour)")

sus_cli = g_cli[g_cli["suspect"]].rename(columns={"clinique": "perimetre"})
sus_med = g_med[g_med["suspect"]].rename(columns={"id_medecin": "perimetre"})
sus_cli.insert(0, "niveau", "clinique")
sus_med.insert(0, "niveau", "medecin")
suspects_annul = pd.concat([sus_cli, sus_med]).sort_values(["niveau", "perimetre", "date_rdv"])
suspects_annul.to_csv(SORTIES / "q5_jours_suspects_annulations.csv", index=False)

# ---- épisodes : d'abord par médecin, puis on regarde si TOUTE la clinique est touchée
# (un médecin qui travaille mardi-jeudi n'a pas de "trou" le week-end : on compte en jours d'activité du médecin)
episodes_med = []
for m, d in g_med[g_med["suspect"]].groupby("id_medecin"):
    cli = medecins.loc[medecins["id_medecin"] == m, "clinique"].iloc[0]
    for jours in episodes_de(d["date_rdv"], rdv.loc[rdv["id_medecin"] == m, "date_rdv"]):
        episodes_med.append({"clinique": cli, "medecin": m, "debut": min(jours), "fin": max(jours)})

episodes = []
for clinique, d in g_cli[g_cli["suspect"]].groupby("clinique"):
    meds_cli = medecins.loc[medecins["clinique"] == clinique, "id_medecin"].tolist()
    for jours in episodes_de(d["date_rdv"], rdv.loc[rdv["clinique"] == clinique, "date_rdv"]):
        debut, fin = min(jours), max(jours)
        touches = sorted({e["medecin"] for e in episodes_med
                          if e["medecin"] in meds_cli and not (e["fin"] < debut or e["debut"] > fin)})
        actifs = rdv[(rdv["clinique"] == clinique) & rdv["date_rdv"].between(debut, fin)]["id_medecin"].nunique()
        if len(touches) / max(actifs, 1) >= SEUIL_CLINIQUE:      # presque tous les médecins : c'est la clinique entière
            episodes.append({"portee": "CLINIQUE", "clinique": clinique, "medecins": "", "debut": debut, "fin": fin,
                             "medecins_touches": f"{len(touches)}/{actifs}"})
couverts = [(e["clinique"], e["debut"], e["fin"]) for e in episodes]
for e in episodes_med:                                              # les autres : épisodes propres à un médecin
    if any(c == e["clinique"] and not (e["fin"] < dd or e["debut"] > ff) for c, dd, ff in couverts):
        continue
    actifs = rdv[(rdv["clinique"] == e["clinique"]) & rdv["date_rdv"].between(e["debut"], e["fin"])]["id_medecin"].nunique()
    episodes.append({"portee": "MEDECIN", "clinique": e["clinique"], "medecins": e["medecin"], "debut": e["debut"], "fin": e["fin"],
                     "medecins_touches": f"1/{actifs}"})

ep = pd.DataFrame(episodes)


def perimetre_masque(e, d_rdv=True):
    """Masque des lignes (rendez-vous ou créneaux) appartenant à l'épisode."""
    if d_rdv:
        m = (rdv["clinique"] == e["clinique"]) & rdv["date_rdv"].between(e["debut"], e["fin"])
        if e["portee"] == "MEDECIN":
            m &= rdv["id_medecin"] == e["medecins"]
    else:
        m = (cren["clinique"] == e["clinique"]) & cren["date_creneau"].between(e["debut"], e["fin"])
        if e["portee"] == "MEDECIN":
            m &= cren["id_medecin"] == e["medecins"]
    return m


def kpi(r, c):
    """Mêmes formules que la macro dbt kpi_agg + taux d'utilisation effective (fct_creneaux)."""
    n = r["statut"].value_counts()
    h, a, t = n.get("HONORE", 0), n.get("ABSENT", 0), n.get("ANNULE_PATIENT_TARDIF", 0)
    return {"n_rdv": len(r), "taux_absence_pct": 100 * a / (h + a) if (h + a) else np.nan,
            "taux_creneaux_perdus_pct": 100 * (a + t) / (h + a + t) if (h + a + t) else np.nan,
            "taux_utilisation_pct": 100 * (c["issue_finale"] == "HONORE").mean() if len(c) else np.nan}


lignes, kpis = [], []
for i, e in ep.sort_values(["debut", "clinique", "medecins"]).reset_index(drop=True).iterrows():
    r = rdv[perimetre_masque(e)]
    c = cren[perimetre_masque(e, d_rdv=False)]
    p0 = p0_cli[e["clinique"]]
    k = int(r["est_annule_clinique"].sum())
    annul = r[r["est_annule_clinique"] == 1]
    sans_reat = annul[annul["est_reattribue"] == 0]
    cr_annul = c[c["issue_finale"] == "ANNULE_SANS_REATTRIBUTION"]
    ident = f"EVT-{i + 1:02d}"
    lignes.append({
        "id_evenement": ident, "portee": e["portee"], "clinique": court(e["clinique"]), "medecins": e["medecins"],
        "debut_detecte": f"{e['debut']:%Y-%m-%d}", "fin_detectee": f"{e['fin']:%Y-%m-%d}",
        "jours_calendaires": (e["fin"] - e["debut"]).days + 1, "medecins_touches": e["medecins_touches"],
        "n_rdv_prevus": len(r), "n_annule_clinique": k, "attendu_normal": round(len(r) * p0, 1),
        "exces_annulations": round(k - len(r) * p0, 1),
        "taux_annul_clinique_pct": round(100 * k / len(r), 1) if len(r) else np.nan,
        "part_reattribuee_pct": round(100 * annul["est_reattribue"].mean(), 1) if len(annul) else np.nan,
        "creneaux_sans_reattribution": len(cr_annul),
        "recette_hypothese_perdue_eur": float(sans_reat["tarif_moyen_hypothese_eur"].sum()),
    })
    # KPI du périmètre (clinique x mois [x spécialité si médecin]) avec / sans l'épisode
    mois = pd.period_range(e["debut"], e["fin"], freq="M")
    rd_m = rdv[(rdv["clinique"] == e["clinique"]) & rdv["date_rdv"].dt.to_period("M").isin(mois)]
    cr_m = cren[(cren["clinique"] == e["clinique"]) & cren["date_creneau"].dt.to_period("M").isin(mois)]
    if e["portee"] == "MEDECIN":
        spec = medecins.loc[medecins["id_medecin"] == e["medecins"], "specialite"].iloc[0]
        rd_m, cr_m = rd_m[rd_m["specialite"] == spec], cr_m[cr_m["specialite"] == spec]
        perim = f"{court(e['clinique'])} / {spec}"
    else:
        perim = f"{court(e['clinique'])} (toutes spécialités)"
    avec = kpi(rd_m, cr_m)
    sans = kpi(rd_m[~rd_m["id_rendez_vous"].isin(r["id_rendez_vous"])], cr_m[~cr_m["id_creneau"].isin(c["id_creneau"])])
    for nom in ["taux_absence_pct", "taux_creneaux_perdus_pct", "taux_utilisation_pct"]:
        kpis.append({"id_evenement": ident, "perimetre": perim, "mois": ", ".join(str(m) for m in mois), "indicateur": nom,
                     "avec_episode": avec[nom], "sans_episode": sans[nom], "ecart_pts": sans[nom] - avec[nom]})
    kpis.append({"id_evenement": ident, "perimetre": perim, "mois": ", ".join(str(m) for m in mois), "indicateur": "n_rdv",
                 "avec_episode": avec["n_rdv"], "sans_episode": sans["n_rdv"], "ecart_pts": np.nan})

episodes_df = pd.DataFrame(lignes)
kpis_df = pd.DataFrame(kpis)
episodes_df.to_csv(SORTIES / "q5_episodes.csv", index=False)
kpis_df.to_csv(SORTIES / "q5_episodes_kpi_avec_sans.csv", index=False)
print(f"Épisodes d'annulations clinique : {len(episodes_df)}")


# %% ---------------------------------------------------------------- 4. Absences patients : écart observé / attendu
# On apprend ce qui rend un patient absent (délai, âge, type, canal, spécialité, jour, heure, et le niveau propre à chaque clinique
# chaque mois, qui absorbe saison et programme de rappels). Puis, jour par jour : absences observées - absences attendues.
FORMULE = ("est_absent ~ C(tranche_delai) + C(tranche_age) + C(type_rdv) + C(canal_reservation) + C(specialite)"
           " + C(jour_semaine) + C(heure_rdv) + C(clinique) * C(annee_mois)")
modele = smf.glm(FORMULE, data=ab, family=sm.families.Binomial()).fit()
ab["p_attendue"] = modele.predict(ab)
ab["var"] = ab["p_attendue"] * (1 - ab["p_attendue"])


def ecart_jour(cles):
    g = ab.groupby(cles).agg(n_rdv=("est_absent", "size"), observe=("est_absent", "sum"),
                             attendu=("p_attendue", "sum"), variance=("var", "sum")).reset_index()
    g["ecart"] = g["observe"] - g["attendu"]
    g["z"] = g["ecart"] / np.sqrt(g["variance"])
    g["p_value"] = 2 * stats.norm.sf(np.abs(g["z"]))
    g.loc[g["attendu"] < ATTENDU_MIN, "p_value"] = 1.0       # trop peu d'absences attendues : on ne teste pas
    return g


abs_tous = ecart_jour(["date_rdv"])
abs_tous["perimetre"] = "TOUTES"
abs_cli = ecart_jour(["clinique", "date_rdv"])
abs_cli["perimetre"] = abs_cli["clinique"].map(court)
abs_all = pd.concat([abs_tous.drop(columns=[], errors="ignore"), abs_cli.drop(columns=["clinique"])], ignore_index=True)
abs_all["q_value"] = benjamini_hochberg(abs_all["p_value"])      # même correction pour toutes les familles de tests
abs_all["suspect"] = abs_all["q_value"] <= FDR
abs_all["sens"] = np.where(abs_all["ecart"] > 0, "plus d'absences que prévu", "moins d'absences que prévu")
sus_abs = abs_all[abs_all["suspect"]].sort_values(["perimetre", "date_rdv"])
sus_abs_out = sus_abs[["perimetre", "date_rdv", "n_rdv", "observe", "attendu", "ecart", "z", "q_value", "sens"]].copy()
sus_abs_out["attendu"] = sus_abs_out["attendu"].round(1)
sus_abs_out["ecart"] = sus_abs_out["ecart"].round(1)
sus_abs_out["z"] = sus_abs_out["z"].round(2)
sus_abs_out.to_csv(SORTIES / "q5_jours_suspects_absences.csv", index=False)
print(f"Jours suspects côté absences : {len(sus_abs)} (sur {len(abs_all)} tests)")

# vérification du modèle : sans anomalie, les z devraient ressembler à une loi normale centrée réduite (écart-type ~ 1)
z_tous = abs_tous.loc[abs_tous["attendu"] >= ATTENDU_MIN, "z"]
print(f"Calibrage des z (toutes cliniques) : moyenne {z_tous.mean():+.2f}, écart-type {z_tous.std():.2f} (idéal : 0 et 1)")


# jours "à surveiller" : les plus gros écarts, même s'ils ne passent pas la barre de la correction. Ils ne sont PAS des événements.
surveiller = (abs_all[(~abs_all["suspect"]) & (abs_all["attendu"] >= ATTENDU_MIN)]
              .assign(z_abs=lambda x: x["z"].abs()).sort_values("z_abs", ascending=False).head(8)
              [["perimetre", "date_rdv", "n_rdv", "observe", "attendu", "z", "q_value"]].copy())
surveiller["attendu"] = surveiller["attendu"].round(1)
surveiller["z"] = surveiller["z"].round(2)
surveiller["q_value"] = surveiller["q_value"].round(2)
surveiller["date_rdv"] = surveiller["date_rdv"].dt.strftime("%Y-%m-%d")
# puissance : pour un jour "typique" (toutes cliniques), quel excès d'absences faudrait-il pour être détecté ?
n_tests = len(abs_all)
z_seuil = stats.norm.isf(FDR / n_tests / 2)               # seuil prudent (type Bonferroni) : le plus sévère possible
typ = abs_tous[abs_tous["attendu"] >= ATTENDU_MIN]
exces_min = z_seuil * np.sqrt(typ["variance"].median())
attendu_typ = typ["attendu"].median()


# %% ---------------------------------------------------------------- 5. Graphiques
fig, axes = plt.subplots(3, 1, figsize=(12, 8), sharex=True)
for ax, (clinique, d) in zip(axes, g_cli.groupby("clinique")):
    d = d.sort_values("date_rdv")
    ax.bar(d["date_rdv"], d["taux_jour_pct"], width=1.0, color=GRIS)
    s = d[d["suspect"]]
    ax.bar(s["date_rdv"], s["taux_jour_pct"], width=1.6, color=ROUGE, label="jour suspect")
    ax.axhline(100 * p0_cli[clinique], color=BLEU, lw=1, ls="--", label="taux normal")
    ax.set_ylabel("% annulé\npar la clinique")
    ax.set_title(court(clinique), loc="left", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
axes[0].legend(frameon=False, loc="upper left", fontsize=8)
fig.suptitle("Part des rendez-vous annulés par la clinique, jour par jour", x=0.01, ha="left", fontsize=12)
fig.tight_layout()
fig.savefig(SORTIES / "q5_annulations_par_jour.png", dpi=130)
plt.close(fig)

fig, ax = plt.subplots(figsize=(12, 4))
t = abs_tous.sort_values("date_rdv")
ax.plot(t["date_rdv"], t["z"], color=GRIS, lw=0.8, marker=".", ms=3)
st = abs_all[(abs_all["perimetre"] == "TOUTES") & abs_all["suspect"]]
ax.scatter(st["date_rdv"], st["z"], color=ROUGE, zorder=3, s=25, label="jour suspect (toutes cliniques)")
for _, r in st.iterrows():
    ax.annotate(f"{r['date_rdv']:%d/%m/%y}", (r["date_rdv"], r["z"]), textcoords="offset points", xytext=(4, 4), fontsize=7)
ax.axhline(0, color=BLEU, lw=1)
for y in (-3, 3):
    ax.axhline(y, color=ORANGE, lw=0.8, ls=":")
ax.set_ylabel("écart / attendu (z)")
ax.set_title("Absences patients : écart du jour par rapport à ce que le modèle attendait", loc="left", fontsize=11)
ax.legend(frameon=False, fontsize=8)
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig(SORTIES / "q5_absences_ecart_attendu.png", dpi=130)
plt.close(fig)


# %% ---------------------------------------------------------------- 6. Épisodes d'absences + brouillon pour dbt
ep_abs = []
for per, d in abs_all[abs_all["suspect"]].groupby("perimetre"):
    for jours in episodes_de(d["date_rdv"], ab.loc[(ab["clinique"].map(court) == per) | (per == "TOUTES"), "date_rdv"]):
        sel = d[d["date_rdv"].between(min(jours), max(jours))]
        ep_abs.append({"perimetre": per, "debut": f"{min(jours):%Y-%m-%d}", "fin": f"{max(jours):%Y-%m-%d}",
                       "jours_flagges": len(jours), "ecart_cumule": round(sel["ecart"].sum(), 1),
                       "z_max_abs": round(sel["z"].abs().max(), 1),
                       "sens": "plus d'absences que prévu" if sel["ecart"].sum() > 0 else "moins d'absences que prévu"})
ep_abs = pd.DataFrame(ep_abs)

# brouillon : seulement les épisodes d'annulations (les plus nets). Les écarts d'absences restent "à surveiller", jamais exclus d'office.
mapping_cli = {court(c): c for c in medecins["clinique"].unique()}
cand = pd.DataFrame({
    "id_evenement": episodes_df["id_evenement"],
    "clinique": episodes_df["clinique"].map(mapping_cli),
    "id_medecin": episodes_df["medecins"],
    "date_debut": episodes_df["debut_detecte"],
    "date_fin": episodes_df["fin_detectee"],
    "cause": "A_CONFIRMER_AVEC_LA_CLINIQUE",
    "traitement_kpi": "A_DECIDER",
})
cand.to_csv(SORTIES / "q5_episodes_candidats.csv", index=False)


# %% ---------------------------------------------------------------- 7. Rapport
fmt_ep = {"recette_hypothese_perdue_eur": "{:,.0f}"}
kp = kpis_df[kpis_df["indicateur"] != "n_rdv"].copy()
kp["indicateur"] = kp["indicateur"].str.replace("_pct", " (%)")
rap = [
    "# Étape 6 - Jours et périodes atypiques (question 5)",
    "",
    "> Les chiffres disent **quand** et **combien**. Aucun ne dit **pourquoi**. Toute cause ci-dessous serait une hypothèse à confirmer avec la clinique.",
    "",
    "## 1. Méthode en deux phrases",
    f"- *Annulations décidées par la clinique* : test binomial jour par jour (clinique x jour et médecin x jour), correction de Benjamini-Hochberg "
    f"à {int(FDR * 100)} %, au moins {MIN_ANNULATIONS} annulations ; les jours flaggés voisins (au plus {TOLERANCE_JOURS} jour d'activité normal entre eux) forment un épisode ; "
    f"l'épisode est dit CLINIQUE si au moins {int(SEUIL_CLINIQUE * 100)} % des médecins actifs sont touchés, sinon MEDECIN.",
    "- *Absences patients* : modèle logistique (délai, âge, type, canal, spécialité, jour, heure, niveau de chaque clinique chaque mois), "
    "puis écart observé - attendu par jour, converti en z-score, mêmes corrections.",
    f"- Taux normal d'annulation clinique : " + ", ".join(f"{court(c)} {100 * p:.2f} %" for c, p in p0_cli.items()) + ".",
    f"- Calibrage des z d'absences (toutes cliniques) : moyenne {z_tous.mean():+.2f}, écart-type {z_tous.std():.2f} (idéal 0 et 1) ; "
    "un écart-type nettement > 1 signifie que le modèle laisse passer de la variation non expliquée, donc trop d'alertes.",
    "",
    f"## 2. Épisodes d'annulations clinique ({len(episodes_df)})",
    md_table(episodes_df, fmt_ep),
    "",
    "Lecture : `exces_annulations` = annulations observées - annulations qu'on aurait vues au taux normal. `part_reattribuee_pct` = part de ces "
    "annulations pour lesquelles un autre patient a repris le créneau. `recette_hypothese_perdue_eur` utilise les tarifs *hypothèses* de dim_specialite.",
    "",
    "## 3. KPI du périmètre avec et sans l'épisode",
    md_table(kp, {"avec_episode": "{:.2f}", "sans_episode": "{:.2f}", "ecart_pts": "{:+.2f}"}),
    "",
    "Lecture : `ecart_pts` = (sans l'épisode) - (avec l'épisode). Un KPI qui bouge beaucoup quand on retire l'épisode est *sensible* à cet épisode.",
    "",
    f"## 4. Jours atypiques côté absences patients ({len(sus_abs)} jours/périmètres signalés)",
    md_table(ep_abs) if len(ep_abs) else "_(aucun)_",
    "",
    f"Puissance du test : un jour typique (toutes cliniques) compte ~{attendu_typ:.0f} absences attendues ; avec la correction pour {n_tests} tests, "
    f"il faut un excès d'au moins ~{exces_min:.0f} absences ce jour-là (soit ~{100 * exces_min / attendu_typ:.0f} % de plus que prévu) pour être détecté de façon sûre. "
    "**Un effet plus faible sur un seul jour peut exister sans être détectable** : absence de signal n'est pas absence d'effet.",
    "",
    "Plus gros écarts non confirmés (à surveiller, pas à exclure) :",
    md_table(surveiller),
    "",
    "Détail jour par jour : `q5_jours_suspects_absences.csv`. Ces signalements sont des **pistes à examiner**, pas des événements validés : "
    "avec des centaines de tests, quelques alertes restent possibles même après correction.",
    "",
    "## 5. Ce qu'il te reste à faire (la partie métier)",
    "1. Pour chaque épisode : est-ce un *événement ponctuel* (qui fausserait les KPI) ou un fonctionnement habituel ? Quelle cause demander à la clinique ?",
    "2. Choisir par épisode `GARDER_ET_ANNOTER` (reste dans les KPI, marqué sur les graphiques) ou `EXCLURE_DES_KPI`, et justifier.",
    "3. Recopier tes choix dans `dbt_tilleuls/seeds/evenements_valides.csv` (modèle : `q5_episodes_candidats.csv`, colonne `traitement_kpi`), puis `dbt build`.",
    "4. Comparer `marts.kpi_mensuel` (tout) et `marts.kpi_mensuel_hors_evenements` (sans les événements exclus).",
]
(SORTIES / "rapport_etape6.md").write_text("\n".join(rap), encoding="utf-8")
print("\n".join(rap[:0]))
print(f"Terminé. Rapport : {SORTIES / 'rapport_etape6.md'}")
