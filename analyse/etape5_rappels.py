# -*- coding: utf-8 -*-
"""
Étape 5 - Le programme de rappels SMS/mail a-t-il fait baisser les absences ? (questions 3 et 4 du README)

Idée : deux cliniques ont démarré les rappels à des dates différentes (Centre, puis Sud), la troisième (Nord) n'en a jamais eu.
Nord sert de "témoin" : ce qui lui arrive montre ce qui serait arrivé aux autres SANS le programme (météo commune, saison, tendance...).
  effet du programme = (évolution de la clinique avec rappels) - (évolution de Nord sur la même période)
C'est la "différence-de-différences" (DiD).

Produit dans analyse/sorties/ :
  q3_naif_vs_did.csv/.png         : avant/après naïf contre DiD
  q3_etude_par_mois.csv/.png      : effet mois par mois (contrôle des tendances parallèles)
  q3_robustesse.csv               : mêmes calculs avec d'autres choix (covariables, fenêtre, placebo)
  q3_sms_vs_mail.csv              : SMS contre mail (comparaison interne, prudence !)
  q3_impact_absences_evitees.csv  : absences évitées et scénario "étendre à la clinique témoin"
  q4_effets_secondaires.csv/.png  : effet sur les annulations et sur les créneaux perdus
  q4_flux_statuts_avant_apres.csv : répartition des statuts avant/après
  rapport_etape5.md

Usage :  python analyse/etape5_rappels.py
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

warnings.filterwarnings("ignore")
RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "ingestion"))
from connexion import se_connecter  # noqa: E402

SORTIES = Path(__file__).resolve().parent / "sorties"
SORTIES.mkdir(exist_ok=True)
BLEU, GRIS, ROUGE, ORANGE = "#2a6f97", "#8d99ae", "#c1121f", "#e07a1f"
COVARIABLES = ("C(tranche_delai) + C(tranche_age) + C(type_rdv) + C(canal_reservation) + C(specialite)"
               " + C(jour_semaine) + C(heure_rdv)")


# %% ---------------------------------------------------------------- 1. Lecture
def lire(requete):
    with se_connecter() as conn, conn.cursor() as cur:
        cur.execute(requete)
        colonnes = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=colonnes)


def md_table(df, formats=None):
    formats = formats or {}
    lignes = ["| " + " | ".join(df.columns) + " |", "|" + "|".join("---" for _ in df.columns) + "|"]
    for _, r in df.astype(object).iterrows():
        cases = []
        for c in df.columns:
            v = r[c]
            cases.append(formats[c].format(v) if c in formats and pd.notna(v) else ("" if pd.isna(v) else str(v)))
        lignes.append("| " + " | ".join(cases) + " |")
    return "\n".join(lignes)


prog = lire("select clinique, date_debut_rappels_sms from marts.dim_clinique")
prog["date_debut_rappels_sms"] = pd.to_datetime(prog["date_debut_rappels_sms"])
CONTROLE = prog.loc[prog["date_debut_rappels_sms"].isna(), "clinique"].iloc[0]
TRAITEES = prog.dropna().sort_values("date_debut_rappels_sms")
DEBUTS = dict(zip(TRAITEES["clinique"], TRAITEES["date_debut_rappels_sms"]))
court = lambda c: c.replace("Clinique_Tilleuls_", "")  # noqa: E731

# base "absence" : rendez-vous honorés ou absents, avec tous les facteurs
ab = lire("select * from marts.mart_analyse_rdv")
for c in ["annee", "mois", "jour_semaine", "heure_rdv", "est_absent"]:
    ab[c] = pd.to_numeric(ab[c]).astype(int)
ab["date_rdv"] = pd.to_datetime(ab["date_rdv"])

# base "tous statuts" : pour les annulations
tout = lire("""select id_rendez_vous, id_patient_fictif, clinique, specialite, date_rdv, statut,
                      est_dans_base_perdus, est_creneau_perdu, est_creneau_perdu_net, tarif_moyen_hypothese_eur
               from marts.fct_rendez_vous""")
tout["date_rdv"] = pd.to_datetime(tout["date_rdv"])
for c in ["est_dans_base_perdus", "est_creneau_perdu", "est_creneau_perdu_net"]:
    tout[c] = pd.to_numeric(tout[c]).astype(int)
tout["tarif_moyen_hypothese_eur"] = pd.to_numeric(tout["tarif_moyen_hypothese_eur"])
for d in (ab, tout):
    d["annee_mois"] = d["date_rdv"].dt.to_period("M").astype(str)
    d["idx_mois"] = d["date_rdv"].dt.year * 12 + d["date_rdv"].dt.month
print(f"Témoin : {court(CONTROLE)} ; cliniques avec rappels : " + ", ".join(f"{court(c)} (dès {d:%d/%m/%Y})" for c, d in DEBUTS.items()))


# %% ---------------------------------------------------------------- 2. Outils d'estimation
def paire(data, traite):
    return data[data["clinique"].isin([traite, CONTROLE])].copy()


def did(data, y, traite, debut, covars=None, fenetre_mois=None, fin=None):
    """Effet du programme, en POINTS de pourcentage, avec clinique + mois fixés ; erreurs groupées par patient."""
    d = paire(data, traite)
    if fenetre_mois:
        d = d[d["date_rdv"] >= debut - pd.DateOffset(months=fenetre_mois)]
    if fin is not None:
        d = d[d["date_rdv"] < fin]
    d["actif"] = ((d["clinique"] == traite) & (d["date_rdv"] >= debut)).astype(int)
    formule = f"{y} ~ actif + C(clinique) + C(annee_mois)" + (f" + {covars}" if covars else "")
    res = smf.ols(formule, data=d).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d["id_patient_fictif"])[0]})
    lo, hi = res.conf_int().loc["actif"]
    return {"effet_pts": 100 * res.params["actif"], "ic95_bas": 100 * lo, "ic95_haut": 100 * hi,
            "p_value": res.pvalues["actif"], "n": int(res.nobs)}


def naif(data, y, traite, debut):
    d = data[data["clinique"] == traite]
    avant = d[(d["date_rdv"] < debut) & (d["date_rdv"] >= debut - pd.DateOffset(months=12))][y].mean()
    apres = d[d["date_rdv"] >= debut][y].mean()
    return 100 * avant, 100 * apres, 100 * (apres - avant)


# %% ---------------------------------------------------------------- 3. Q3 : effet sur le taux d'absence
lignes, robustesse = [], []
for cli, debut in DEBUTS.items():
    avant, apres, ecart = naif(ab, "est_absent", cli, debut)
    r_simple = did(ab, "est_absent", cli, debut)
    r_ajuste = did(ab, "est_absent", cli, debut, covars=COVARIABLES)
    lignes.append({"clinique": court(cli), "debut": f"{debut:%d/%m/%Y}", "taux_avant_pct": avant, "taux_apres_pct": apres,
                   "naif_pts": ecart, "did_pts": r_simple["effet_pts"], "did_ic95_bas": r_simple["ic95_bas"],
                   "did_ic95_haut": r_simple["ic95_haut"], "did_p_value": r_simple["p_value"]})
    robustesse.append({"clinique": court(cli), "variante": "DiD de base (clinique + mois fixés)", **r_simple})
    robustesse.append({"clinique": court(cli), "variante": "DiD ajusté (+ délai, âge, type, canal, spécialité, jour, heure)", **r_ajuste})
    robustesse.append({"clinique": court(cli), "variante": "DiD sur 12 mois avant seulement",
                       **did(ab, "est_absent", cli, debut, fenetre_mois=12)})
    robustesse.append({"clinique": court(cli), "variante": "DiD sans les 2 premiers mois (montée en charge)",
                       **did(ab[~((ab["clinique"] == cli) & (ab["date_rdv"] >= debut) & (ab["date_rdv"] < debut + pd.DateOffset(months=2)))
                                & ~((ab["clinique"] == CONTROLE) & (ab["date_rdv"] >= debut) & (ab["date_rdv"] < debut + pd.DateOffset(months=2)))],
                             "est_absent", cli, debut)})
    # placebo : on fait comme si le programme avait démarré 6 mois plus tôt, en n'utilisant que des données d'AVANT le vrai démarrage
    r_pl = did(ab, "est_absent", cli, debut - pd.DateOffset(months=6), fin=debut)
    robustesse.append({"clinique": court(cli), "variante": "PLACEBO : faux démarrage 6 mois plus tôt (devrait être ~0)", **r_pl})

q3 = pd.DataFrame(lignes)
q3.to_csv(SORTIES / "q3_naif_vs_did.csv", index=False, encoding="utf-8-sig")
rob = pd.DataFrame(robustesse)
rob.to_csv(SORTIES / "q3_robustesse.csv", index=False, encoding="utf-8-sig")

# --- étude par mois : l'effet apparaît-il APRÈS le démarrage, et pas avant ?
etudes, wald = {}, []
for cli, debut in DEBUTS.items():
    d = paire(ab, cli)
    d["rel"] = d["idx_mois"] - (debut.year * 12 + debut.month)
    d = d[(d["rel"] >= -12)]
    rels = sorted(r for r in d["rel"].unique() if r != -1)
    for r in rels:
        d[f"R{r + 20}"] = ((d["clinique"] == cli) & (d["rel"] == r)).astype(int)
    noms = [f"R{r + 20}" for r in rels]
    res = smf.ols("est_absent ~ " + " + ".join(noms) + " + C(clinique) + C(annee_mois)", data=d).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(d["id_patient_fictif"])[0]})
    ci = res.conf_int()
    tab = pd.DataFrame({"mois_relatif": rels, "effet_pts": [100 * res.params[n] for n in noms],
                        "ic95_bas": [100 * ci.loc[n, 0] for n in noms], "ic95_haut": [100 * ci.loc[n, 1] for n in noms]})
    tab.insert(0, "clinique", court(cli))
    etudes[cli] = tab
    pre = [f"R{r + 20}" for r in rels if r < -1]
    w = res.wald_test(", ".join(f"{n} = 0" for n in pre), use_f=False, scalar=True)
    wald.append({"clinique": court(cli), "test": "avant démarrage : tous les écarts = 0 ?", "p_value": float(w.pvalue)})
q3_mois = pd.concat(etudes.values(), ignore_index=True)
q3_mois.to_csv(SORTIES / "q3_etude_par_mois.csv", index=False, encoding="utf-8-sig")
wald = pd.DataFrame(wald)

fig, axes = plt.subplots(1, len(DEBUTS), figsize=(6.2 * len(DEBUTS), 4.8), sharey=True)
axes = np.atleast_1d(axes)
for ax, (cli, tab) in zip(axes, etudes.items()):
    ax.axhline(0, color=GRIS, lw=1)
    ax.axvline(-0.5, color=ROUGE, ls="--", lw=1)
    ax.errorbar(tab["mois_relatif"], tab["effet_pts"], yerr=[tab["effet_pts"] - tab["ic95_bas"], tab["ic95_haut"] - tab["effet_pts"]],
                fmt="o", color=BLEU, ecolor=GRIS, ms=4, lw=1)
    ax.set_title(f"{court(cli)} : écart avec {court(CONTROLE)}, mois par mois\n(0 = mois du démarrage ; référence = mois -1)", fontsize=10)
    ax.set_xlabel("Mois avant / après le démarrage des rappels")
    ax.grid(alpha=0.25)
axes[0].set_ylabel("Écart de taux d'absence (points)")
fig.tight_layout()
fig.savefig(SORTIES / "q3_etude_par_mois.png", dpi=140)
plt.close(fig)

# --- naïf contre DiD
fig, ax = plt.subplots(figsize=(7.5, 4.6))
x = np.arange(len(q3))
ax.bar(x - 0.18, q3["naif_pts"], 0.36, color=GRIS, label="Avant/après naïf")
ax.bar(x + 0.18, q3["did_pts"], 0.36, color=BLEU, label="Différence-de-différences",
       yerr=[q3["did_pts"] - q3["did_ic95_bas"], q3["did_ic95_haut"] - q3["did_pts"]], error_kw={"lw": 1.2, "ecolor": "#222"})
ax.axhline(0, color="#222", lw=0.8)
ax.set_xticks(x)
ax.set_xticklabels(q3["clinique"])
ax.set_ylabel("Variation du taux d'absence (points)")
ax.set_title("Effet estimé du programme de rappels sur le taux d'absence")
ax.legend()
ax.grid(axis="y", alpha=0.25)
fig.tight_layout()
fig.savefig(SORTIES / "q3_naif_vs_did.png", dpi=140)
plt.close(fig)

# --- SMS contre mail : comparaison INTERNE aux cliniques avec programme, après démarrage (prudence : les groupes ne sont pas tirés au sort)
post = pd.concat([ab[(ab["clinique"] == c) & (ab["date_rdv"] >= d)] for c, d in DEBUTS.items()])
m = smf.logit("est_absent ~ C(rappel_envoye, Treatment(reference='AUCUN')) + C(clinique) + " + COVARIABLES, data=post).fit(disp=0)
ci = m.conf_int()
sm_rows = []
for niveau in ["EMAIL", "SMS"]:
    n = f"C(rappel_envoye, Treatment(reference='AUCUN'))[T.{niveau}]"
    sm_rows.append({"comparaison": f"{niveau} contre aucun rappel", "odds_ratio": np.exp(m.params[n]),
                    "ic95_bas": np.exp(ci.loc[n, 0]), "ic95_haut": np.exp(ci.loc[n, 1]), "p_value": m.pvalues[n],
                    "n_rdv": int((post["rappel_envoye"] == niveau).sum())})
nE = "C(rappel_envoye, Treatment(reference='AUCUN'))[T.EMAIL]"
nS = "C(rappel_envoye, Treatment(reference='AUCUN'))[T.SMS]"
diff = m.t_test(f"{nS} - {nE} = 0")
est, se = float(diff.effect[0]), float(diff.sd[0][0])
sm_rows.append({"comparaison": "SMS contre mail", "odds_ratio": np.exp(est), "ic95_bas": np.exp(est - 1.96 * se),
                "ic95_haut": np.exp(est + 1.96 * se), "p_value": float(diff.pvalue), "n_rdv": int((post["rappel_envoye"] != "AUCUN").sum())})
sms_mail = pd.DataFrame(sm_rows)
sms_mail.to_csv(SORTIES / "q3_sms_vs_mail.csv", index=False, encoding="utf-8-sig")
part_rappeles = post.groupby("clinique")["rappel_envoye"].apply(lambda s: 100 * (s != "AUCUN").mean()).reset_index(name="part_rdv_rappeles_pct")

# --- impact : absences évitées (cliniques avec programme) + scénario "étendre à la clinique témoin"
imp = []
for _, r in q3.iterrows():
    cli = "Clinique_Tilleuls_" + r["clinique"]
    n_post = int(((ab["clinique"] == cli) & (ab["date_rdv"] >= DEBUTS[cli])).sum())
    imp.append({"perimetre": f"{r['clinique']} depuis le démarrage", "n_rdv_concernes": n_post,
                "absences_evitees": -r["did_pts"] / 100 * n_post,
                "ic95_bas": -r["did_ic95_haut"] / 100 * n_post, "ic95_haut": -r["did_ic95_bas"] / 100 * n_post})
effet_moyen = np.average(q3["did_pts"], weights=[x["n_rdv_concernes"] for x in imp]) / 100
bas_moyen = np.average(q3["did_ic95_bas"], weights=[x["n_rdv_concernes"] for x in imp]) / 100
haut_moyen = np.average(q3["did_ic95_haut"], weights=[x["n_rdv_concernes"] for x in imp]) / 100
nord25 = ab[(ab["clinique"] == CONTROLE) & (ab["annee"] == 2025)]
tarif = tout[(tout["clinique"] == CONTROLE) & (tout["date_rdv"].dt.year == 2025) & tout["statut"].isin(["HONORE", "ABSENT"])]["tarif_moyen_hypothese_eur"].mean()
evit = -effet_moyen * len(nord25)
imp.append({"perimetre": f"SCÉNARIO : étendre à {court(CONTROLE)} (sur une année comme 2025, effet moyen des 2 cliniques)",
            "n_rdv_concernes": len(nord25), "absences_evitees": evit,
            "ic95_bas": -haut_moyen * len(nord25), "ic95_haut": -bas_moyen * len(nord25)})
impact = pd.DataFrame(imp)
impact["recette_hypothese_eur"] = impact["absences_evitees"] * tarif
impact.to_csv(SORTIES / "q3_impact_absences_evitees.csv", index=False, encoding="utf-8-sig")

# %% ---------------------------------------------------------------- 4. Q4 : effets secondaires sur les annulations
hors_clinique = tout[tout["statut"] != "ANNULE_CLINIQUE"].copy()  # on met de côté les annulations décidées par la clinique
for nom, st in [("y_absent", "ABSENT"), ("y_anticipe", "ANNULE_PATIENT_ANTICIPE"), ("y_tardif", "ANNULE_PATIENT_TARDIF"), ("y_honore", "HONORE")]:
    hors_clinique[nom] = (hors_clinique["statut"] == st).astype(int)
base_perdus = tout[tout["est_dans_base_perdus"] == 1]
SORTIES_Q4 = [
    ("Part de rendez-vous ABSENTS (sur tous les rendez-vous hors annulation clinique)", hors_clinique, "y_absent"),
    ("Part d'annulations patient ANTICIPÉES (48 h ou plus avant)", hors_clinique, "y_anticipe"),
    ("Part d'annulations patient TARDIVES (moins de 48 h)", hors_clinique, "y_tardif"),
    ("Part de rendez-vous HONORÉS", hors_clinique, "y_honore"),
    ("Taux de créneaux perdus (définition officielle)", base_perdus, "est_creneau_perdu"),
    ("Taux de créneaux perdus NETS (après réattribution)", base_perdus, "est_creneau_perdu_net"),
]
q4 = []
for cli, debut in DEBUTS.items():
    for libelle, data, y in SORTIES_Q4:
        r = did(data, y, cli, debut)
        q4.append({"clinique": court(cli), "indicateur": libelle, "effet_pts": r["effet_pts"], "ic95_bas": r["ic95_bas"],
                   "ic95_haut": r["ic95_haut"], "p_value": r["p_value"]})
q4 = pd.DataFrame(q4)
q4.to_csv(SORTIES / "q4_effets_secondaires.csv", index=False, encoding="utf-8-sig")

flux = []
for cli, debut in list(DEBUTS.items()) + [(CONTROLE, None)]:
    for ref_cli, ref_debut in list(DEBUTS.items())[:1] if cli == CONTROLE else [(cli, debut)]:
        d = hors_clinique[hors_clinique["clinique"] == cli]
        for periode, masque in [("12 mois avant", (d["date_rdv"] < ref_debut) & (d["date_rdv"] >= ref_debut - pd.DateOffset(months=12))),
                                ("après", d["date_rdv"] >= ref_debut)]:
            s = d[masque]["statut"].value_counts(normalize=True) * 100
            flux.append({"clinique": court(cli) + (" (témoin, mêmes dates que " + court(ref_cli) + ")" if cli == CONTROLE else ""),
                         "periode": periode, "n": int(masque.sum()), **{k: s.get(k, 0.0) for k in
                         ["HONORE", "ABSENT", "ANNULE_PATIENT_ANTICIPE", "ANNULE_PATIENT_TARDIF"]}})
flux = pd.DataFrame(flux)
flux.to_csv(SORTIES / "q4_flux_statuts_avant_apres.csv", index=False, encoding="utf-8-sig")

fig, ax = plt.subplots(figsize=(10, 4.6 + 0.4 * len(DEBUTS)))
labels = list(dict.fromkeys(q4["indicateur"]))
hauteur = 0.8 / len(DEBUTS)
cols = [BLEU, ORANGE, "#3a9d6e"]
for k, (cli, sous) in enumerate(q4.groupby("clinique", sort=False)):
    sous = sous.set_index("indicateur").loc[labels]
    pos = np.arange(len(labels)) + k * hauteur
    ax.barh(pos, sous["effet_pts"], height=hauteur * 0.9, color=cols[k % 3], label=cli,
            xerr=[sous["effet_pts"] - sous["ic95_bas"], sous["ic95_haut"] - sous["effet_pts"]], error_kw={"lw": 1, "ecolor": "#222"})
ax.axvline(0, color="#222", lw=0.8)
ax.set_yticks(np.arange(len(labels)) + hauteur * (len(DEBUTS) - 1) / 2)
ax.set_yticklabels(labels, fontsize=8)
ax.invert_yaxis()
ax.set_xlabel("Effet du programme (points de pourcentage, vs clinique témoin)")
ax.set_title("Que change le programme de rappels, au-delà des absences ?")
ax.legend(title="Clinique")
ax.grid(axis="x", alpha=0.25)
fig.tight_layout()
fig.savefig(SORTIES / "q4_effets_secondaires.png", dpi=140)
plt.close(fig)

# %% ---------------------------------------------------------------- 5. Rapport
rapport = [
    "# Étape 5 - Effet du programme de rappels (rapport généré automatiquement)",
    "",
    f"- Clinique témoin (jamais de rappels) : **{court(CONTROLE)}**.",
    "- Démarrages : " + " ; ".join(f"**{court(c)}** le {d:%d/%m/%Y}" for c, d in DEBUTS.items()) + ".",
    "- Effets en **points de pourcentage** de taux d'absence (négatif = moins d'absences). Erreurs regroupées par patient.",
    "",
    "## Question 3 - Le programme a-t-il marché ?",
    "",
    "### Avant/après naïf contre différence-de-différences",
    md_table(q3, {"taux_avant_pct": "{:.2f}", "taux_apres_pct": "{:.2f}", "naif_pts": "{:+.2f}", "did_pts": "{:+.2f}",
                  "did_ic95_bas": "{:+.2f}", "did_ic95_haut": "{:+.2f}", "did_p_value": "{:.4g}"}),
    "",
    "![naïf contre DiD](q3_naif_vs_did.png)",
    "",
    "### Les tendances étaient-elles parallèles AVANT le démarrage ? (condition de validité)",
    md_table(wald, {"p_value": "{:.3f}"}),
    "Un p élevé (> 0,05) ne contredit pas l'hypothèse de tendances parallèles ; un p faible l'ébranle.",
    "",
    "![étude par mois](q3_etude_par_mois.png)",
    "",
    "### Robustesse : les conclusions tiennent-elles si on change de méthode ?",
    md_table(rob[["clinique", "variante", "effet_pts", "ic95_bas", "ic95_haut", "p_value"]],
             {"effet_pts": "{:+.2f}", "ic95_bas": "{:+.2f}", "ic95_haut": "{:+.2f}", "p_value": "{:.4g}"}),
    "",
    "### SMS contre mail (comparaison interne, après démarrage, prudence)",
    md_table(sms_mail, {"odds_ratio": "{:.2f}", "ic95_bas": "{:.2f}", "ic95_haut": "{:.2f}", "p_value": "{:.4g}"}),
    "",
    "Part des rendez-vous réellement rappelés après démarrage :",
    md_table(part_rappeles, {"part_rdv_rappeles_pct": "{:.1f}"}),
    "",
    "### Absences évitées (estimation) et scénario",
    md_table(impact, {"absences_evitees": "{:.0f}", "ic95_bas": "{:.0f}", "ic95_haut": "{:.0f}", "recette_hypothese_eur": "{:,.0f}"}),
    f"Recette = absences évitées x tarif moyen d'hypothèse ({tarif:.1f} EUR pour {court(CONTROLE)}). Ce sont des ordres de grandeur, pas des promesses.",
    "",
    "## Question 4 - Effets secondaires sur les annulations",
    md_table(q4, {"effet_pts": "{:+.2f}", "ic95_bas": "{:+.2f}", "ic95_haut": "{:+.2f}", "p_value": "{:.4g}"}),
    "",
    "![effets secondaires](q4_effets_secondaires.png)",
    "",
    "### Répartition des statuts avant et après (en %, hors annulations décidées par la clinique)",
    md_table(flux, {"HONORE": "{:.2f}", "ABSENT": "{:.2f}", "ANNULE_PATIENT_ANTICIPE": "{:.2f}", "ANNULE_PATIENT_TARDIF": "{:.2f}"}),
    "",
    "## Limites à écrire dans ta restitution",
    "- **Une seule clinique témoin** : si Nord a connu un événement particulier pendant la période, il fausse la comparaison.",
    "- **Pas de tirage au sort** : les cliniques n'ont pas été choisies au hasard pour démarrer plus tôt ou plus tard.",
    "- **Tendances parallèles** : on ne peut que vérifier qu'elles l'étaient AVANT, pas qu'elles le seraient restées APRÈS.",
    "- **SMS contre mail** : les patients qui reçoivent un SMS ne sont pas tirés au sort, donc cette comparaison est indicative.",
    "- **Tarifs** : hypothèses pédagogiques, pas des chiffres réels.",
    "",
]
(SORTIES / "rapport_etape5.md").write_text("\n".join(rapport), encoding="utf-8")
print("Terminé. Ouvre analyse/sorties/rapport_etape5.md")
