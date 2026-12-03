# -*- coding: utf-8 -*-
"""
Étape 4 - Quels rendez-vous sont non honorés, où, quand, chez qui ? (questions 1 et 2 du README)

Ce script lit la table marts.mart_analyse_rdv (rendez-vous dont l'issue est HONORE ou ABSENT), puis produit dans
analyse/sorties/ :
  - q1_evolution_*.csv / .png    : le taux d'absence baisse-t-il ? partout pareil ?
  - q2_taux_par_facteur.csv/.png : taux d'absence pour chaque modalité de chaque facteur (un facteur à la fois)
  - q2_modele_odds_ratios.csv/.png : modèle logistique (tous les facteurs ensemble)
  - q2_importance_facteurs.csv   : quels facteurs comptent vraiment une fois les autres pris en compte
  - rapport_etape4.md            : tout ça dans un seul document

ATTENTION : association n'est pas causalité. Pour juger l'effet du programme de rappels, on attend l'étape 5.
Usage :  python analyse/etape4_facteurs.py
"""
import re
import sys
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # on enregistre des images sans ouvrir de fenêtre
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.proportion import proportion_confint, proportions_ztest

warnings.filterwarnings("ignore")
RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "ingestion"))
from connexion import se_connecter  # noqa: E402

SORTIES = Path(__file__).resolve().parent / "sorties"
SORTIES.mkdir(exist_ok=True)
JOURS = ["Lun", "Mar", "Mer", "Jeu", "Ven"]
BLEU, GRIS, ROUGE = "#2a6f97", "#8d99ae", "#c1121f"


# %% ---------------------------------------------------------------- 1. Lecture des données
def lire(requete):
    with se_connecter() as conn, conn.cursor() as cur:
        cur.execute(requete)
        colonnes = [d.name for d in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=colonnes)


def md_table(df, formats=None):
    """Petit convertisseur DataFrame -> tableau Markdown (sans dépendance supplémentaire)."""
    formats = formats or {}
    lignes = ["| " + " | ".join(df.columns) + " |", "|" + "|".join("---" for _ in df.columns) + "|"]
    for _, r in df.astype(object).iterrows():
        cases = []
        for c in df.columns:
            v = r[c]
            cases.append(formats[c].format(v) if c in formats and pd.notna(v) else ("" if pd.isna(v) else str(v)))
        lignes.append("| " + " | ".join(cases) + " |")
    return "\n".join(lignes)


df = lire("select * from marts.mart_analyse_rdv")
prog = lire("select clinique, date_debut_rappels_sms from marts.dim_clinique")
for c in ["annee", "mois", "jour_semaine", "heure_rdv", "delai_reservation_jours", "est_absent"]:
    df[c] = pd.to_numeric(df[c]).astype(int)
df["est_vacances_scolaires"] = df["est_vacances_scolaires"].astype(int)
df["date_rdv"] = pd.to_datetime(df["date_rdv"])
df["date_heure_rendez_vous"] = pd.to_datetime(df["date_heure_rendez_vous"])
df["mois_debut"] = df["date_rdv"].dt.to_period("M").dt.to_timestamp()
df["t_mois"] = (df["annee"] - 2024) * 12 + df["mois"] - 1

# Historique du patient : uniquement ce qui s'est passé AVANT ce rendez-vous (pas de triche sur l'avenir)
df = df.sort_values(["id_patient_fictif", "date_heure_rendez_vous", "id_rendez_vous"]).reset_index(drop=True)
g = df.groupby("id_patient_fictif")
df["rdv_passes"] = g.cumcount()
df["abs_passees"] = g["est_absent"].cumsum() - df["est_absent"]
df["historique"] = np.select(
    [df["rdv_passes"] == 0, df["abs_passees"] == 0, df["abs_passees"] == 1],
    ["1_Premier rdv observé", "2_Déjà venu, 0 absence", "3_Une absence passée"],
    "4_Plusieurs absences passées",
)

N, TAUX = len(df), df["est_absent"].mean()
print(f"{N} rendez-vous analysés ; taux d'absence global {100 * TAUX:.2f} %")


def wilson(k, n):
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return lo, hi


# %% ---------------------------------------------------------------- 2. Q1 : évolution
def taux_groupe(cles):
    t = df.groupby(cles)["est_absent"].agg(absents="sum", n="count").reset_index()
    t["taux_pct"] = 100 * t["absents"] / t["n"]
    b = [wilson(k, n) for k, n in zip(t["absents"], t["n"])]
    t["ic95_bas_pct"] = [100 * x[0] for x in b]
    t["ic95_haut_pct"] = [100 * x[1] for x in b]
    return t


q1_cli = taux_groupe(["clinique", "annee"])
q1_spe = taux_groupe(["specialite", "annee"])
q1_tot = taux_groupe(["annee"])
q1_cli.to_csv(SORTIES / "q1_evolution_par_clinique.csv", index=False, encoding="utf-8-sig")
q1_spe.to_csv(SORTIES / "q1_evolution_par_specialite.csv", index=False, encoding="utf-8-sig")

# 2024 -> 2025 : la différence est-elle plus grande que le hasard ? (test sur deux proportions)
tests = []
for nom, sous in [("TOUTES", df)] + [(c, df[df["clinique"] == c]) for c in sorted(df["clinique"].unique())]:
    a24, a25 = sous[sous["annee"] == 2024]["est_absent"], sous[sous["annee"] == 2025]["est_absent"]
    z, p = proportions_ztest([a24.sum(), a25.sum()], [len(a24), len(a25)])
    tests.append({"perimetre": nom, "taux_2024_pct": 100 * a24.mean(), "taux_2025_pct": 100 * a25.mean(),
                  "ecart_pts": 100 * (a25.mean() - a24.mean()), "p_value": p})
q1_tests = pd.DataFrame(tests)
q1_tests.to_csv(SORTIES / "q1_tests_2024_vs_2025.csv", index=False, encoding="utf-8-sig")

# graphique mensuel : un point par mois, trait = moyenne glissante sur 3 mois (pondérée par les effectifs)
mens = df.groupby(["clinique", "mois_debut"])["est_absent"].agg(a="sum", n="count").reset_index()
fig, ax = plt.subplots(figsize=(11, 5.5))
couleurs = {c: col for c, col in zip(sorted(df["clinique"].unique()), ["#2a6f97", "#e07a1f", "#3a9d6e"])}
for cli, sous in mens.groupby("clinique"):
    sous = sous.sort_values("mois_debut")
    lisse = sous["a"].rolling(3, min_periods=1).sum() / sous["n"].rolling(3, min_periods=1).sum()
    ax.plot(sous["mois_debut"], 100 * sous["a"] / sous["n"], "o", color=couleurs[cli], alpha=0.30, ms=4)
    ax.plot(sous["mois_debut"], 100 * lisse, "-", color=couleurs[cli], lw=2.2, label=cli.replace("Clinique_Tilleuls_", ""))
for _, r in prog.dropna().iterrows():
    d = pd.Timestamp(r["date_debut_rappels_sms"])
    ax.axvline(d, color=couleurs[r["clinique"]], ls="--", lw=1)
    ax.text(d, ax.get_ylim()[1], " rappels " + r["clinique"].replace("Clinique_Tilleuls_", ""), rotation=90,
            va="top", ha="right", fontsize=8, color=couleurs[r["clinique"]])
ax.set_ylabel("Taux d'absence (%)")
ax.set_title("Taux d'absence par mois et par clinique (points = mois, trait = moyenne glissante 3 mois)")
ax.grid(alpha=0.25)
ax.legend(title="Clinique", loc="lower left")
fig.tight_layout()
fig.savefig(SORTIES / "q1_evolution_mensuelle.png", dpi=150)
plt.close(fig)

# %% ---------------------------------------------------------------- 3. Q2 : un facteur à la fois
FACTEURS = [
    ("tranche_delai", "Délai de réservation"),
    ("jour_semaine", "Jour de la semaine"),
    ("heure_rdv", "Heure du rendez-vous"),
    ("tranche_age", "Tranche d'âge"),
    ("type_rdv", "Type de rendez-vous"),
    ("canal_reservation", "Canal de réservation"),
    ("specialite", "Spécialité"),
    ("clinique", "Clinique"),
    ("mois", "Mois de l'année"),
    ("est_vacances_scolaires", "Vacances scolaires (0/1)"),
    ("rappel_envoye", "Rappel envoyé"),
    ("canal_contact", "Canal de contact du patient"),
    ("historique", "Historique du patient"),
]
lignes = []
for col, nom in FACTEURS:
    t = taux_groupe([col])
    t.insert(0, "facteur", nom)
    t = t.rename(columns={col: "modalite"})
    t["modalite"] = t["modalite"].astype(str)
    lignes.append(t)
uni = pd.concat(lignes, ignore_index=True)
uni.to_csv(SORTIES / "q2_taux_par_facteur.csv", index=False, encoding="utf-8-sig")

fig, axes = plt.subplots(5, 3, figsize=(14, 17))
for ax, (col, nom) in zip(axes.ravel(), FACTEURS):
    t = uni[uni["facteur"] == nom].copy()
    if col == "jour_semaine":
        t["modalite"] = [JOURS[int(m) - 1] for m in t["modalite"]]
    if col == "tranche_delai":
        t["modalite"] = t["modalite"].str[2:]
    if col in ("heure_rdv", "mois", "est_vacances_scolaires"):
        t = t.sort_values("modalite", key=lambda s: s.astype(int))
    ax.bar(t["modalite"], t["taux_pct"], color=BLEU, alpha=0.85,
           yerr=[t["taux_pct"] - t["ic95_bas_pct"], t["ic95_haut_pct"] - t["taux_pct"]], error_kw={"lw": 1, "ecolor": "#333"})
    ax.axhline(100 * TAUX, color=ROUGE, ls="--", lw=1)
    ax.set_title(nom, fontsize=11)
    ax.tick_params(axis="x", labelrotation=45, labelsize=8)
    ax.set_ylabel("Taux d'absence (%)", fontsize=8)
for ax in axes.ravel()[len(FACTEURS):]:
    ax.axis("off")
fig.suptitle("Taux d'absence selon chaque facteur, pris isolément (barres d'erreur = intervalle de confiance 95 % ; tirets = moyenne)", y=0.995)
fig.tight_layout()
fig.savefig(SORTIES / "q2_taux_par_facteur.png", dpi=130)
plt.close(fig)

# %% ---------------------------------------------------------------- 4. Q2 : tous les facteurs ensemble (régression logistique)
REFS = {
    "tranche_delai": "'3_8-14 j'", "jour_semaine": "3", "heure_rdv": "10", "tranche_age": "'50-64'",
    "type_rdv": "'SUIVI'", "canal_reservation": "'TELEPHONE'", "specialite": "'Cardiologie'",
    "clinique": "'Clinique_Tilleuls_Centre'", "mois": "1", "est_vacances_scolaires": "0",
    "rappel_envoye": "'AUCUN'", "canal_contact": "'SMS'", "historique": "'1_Premier rdv observé'",
}
TERMES = {col: f"C({col}, Treatment(reference={ref}))" for col, ref in REFS.items()}


def ajuster(termes, data):
    formule = "est_absent ~ " + " + ".join(list(termes.values()) + ["t_mois"])
    return smf.glm(formule, data=data, family=sm.families.Binomial()).fit()


complet = ajuster(TERMES, df)

# importance : de combien le modèle se dégrade-t-il si on retire ce facteur ? (test du rapport de vraisemblance)
imp = []
for col, nom in FACTEURS:
    sans = ajuster({k: v for k, v in TERMES.items() if k != col}, df)
    lr = sans.deviance - complet.deviance
    ddl = int(complet.df_model - sans.df_model)
    imp.append({"facteur": nom, "variable": col, "ddl": ddl, "chi2": lr, "p_value": stats.chi2.sf(lr, ddl)})
sans_t = smf.glm("est_absent ~ " + " + ".join(TERMES.values()), data=df, family=sm.families.Binomial()).fit()
lr_t = sans_t.deviance - complet.deviance
imp.append({"facteur": "Tendance dans le temps (mois écoulés)", "variable": "t_mois", "ddl": 1, "chi2": lr_t,
            "p_value": stats.chi2.sf(lr_t, 1)})
imp = pd.DataFrame(imp).sort_values("chi2", ascending=False).reset_index(drop=True)
imp.insert(0, "rang", imp.index + 1)
imp.to_csv(SORTIES / "q2_importance_facteurs.csv", index=False, encoding="utf-8-sig")

# odds ratios : "x1,5" = 50 % de chances en plus (en termes de cotes) par rapport à la modalité de référence
ci = complet.conf_int()
orr = pd.DataFrame({"parametre": complet.params.index, "odds_ratio": np.exp(complet.params.values),
                    "ic95_bas": np.exp(ci[0].values), "ic95_haut": np.exp(ci[1].values), "p_value": complet.pvalues.values})
orr = orr[orr["parametre"] != "Intercept"].reset_index(drop=True)


def decoder(p):
    m = re.match(r"C\((\w+), Treatment\(reference=(.*?)\)\)\[T\.(.*)\]", p)
    if not m:
        return "Tendance", "par mois écoulé", ""
    var, ref, niveau = m.group(1), m.group(2).strip("'"), m.group(3)
    nom = dict(FACTEURS)[var]
    if var == "jour_semaine":
        niveau, ref = JOURS[int(niveau) - 1], JOURS[int(ref) - 1]
    if var == "tranche_delai":
        niveau, ref = niveau[2:], ref[2:]
    return nom, niveau, ref


dec = orr["parametre"].apply(decoder)
orr["facteur"] = [d[0] for d in dec]
orr["modalite"] = [d[1] for d in dec]
orr["reference"] = [d[2] for d in dec]
orr = orr[["facteur", "modalite", "reference", "odds_ratio", "ic95_bas", "ic95_haut", "p_value"]]
orr.to_csv(SORTIES / "q2_modele_odds_ratios.csv", index=False, encoding="utf-8-sig")

# graphique en forêt (sans les 12 mois pour rester lisible)
fo = orr[~orr["facteur"].isin(["Mois de l'année"])].iloc[::-1].reset_index(drop=True)
fig, ax = plt.subplots(figsize=(10, 0.28 * len(fo) + 1.5))
sig = fo["p_value"] < 0.05
ax.errorbar(fo["odds_ratio"], range(len(fo)),
            xerr=[fo["odds_ratio"] - fo["ic95_bas"], fo["ic95_haut"] - fo["odds_ratio"]], fmt="none", ecolor=GRIS, lw=1)
ax.scatter(fo["odds_ratio"][sig], np.array(range(len(fo)))[sig], color=BLEU, zorder=3, s=22, label="significatif (p < 0,05)")
ax.scatter(fo["odds_ratio"][~sig], np.array(range(len(fo)))[~sig], color=GRIS, zorder=3, s=22, label="non significatif")
ax.axvline(1, color=ROUGE, ls="--", lw=1)
ax.set_yticks(range(len(fo)))
ax.set_yticklabels([f"{a} : {b}  (réf. {c})" if c else f"{a}" for a, b, c in zip(fo["facteur"], fo["modalite"], fo["reference"])], fontsize=7)
ax.set_xscale("log")
ax.set_xticks([0.5, 0.6, 0.7, 0.8, 1, 1.25, 1.5, 2, 2.5])
ax.set_xticklabels(["0,5", "0,6", "0,7", "0,8", "1", "1,25", "1,5", "2", "2,5"])
ax.set_xlabel("Odds ratio (échelle log) : plus de 1 = plus d'absences que la référence")
ax.legend(loc="lower right", fontsize=8)
ax.grid(axis="x", alpha=0.25)
fig.tight_layout()
fig.savefig(SORTIES / "q2_modele_odds_ratios.png", dpi=140)
plt.close(fig)

# qualité de prédiction : AUC sur 30 % des rendez-vous mis de côté (0,5 = hasard, 1 = parfait)
rng = np.random.default_rng(42)
masque = rng.random(N) < 0.7
appr, test = df[masque], df[~masque]
m_train = ajuster(TERMES, appr)
p_test = m_train.predict(test)
y = test["est_absent"].to_numpy()
rangs = stats.rankdata(p_test)
n1, n0 = y.sum(), len(y) - y.sum()
AUC = (rangs[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
print(f"AUC (test) = {AUC:.3f}")

# %% ---------------------------------------------------------------- 5. Rapport
rapport = [
    "# Étape 4 - Évolution et facteurs d'absence (rapport généré automatiquement)",
    "",
    f"- Rendez-vous analysés (honorés ou absents) : **{N}**, de {df['date_rdv'].min():%d/%m/%Y} à {df['date_rdv'].max():%d/%m/%Y}.",
    f"- Taux d'absence global : **{100 * TAUX:.2f} %**.",
    f"- Pouvoir de prédiction du modèle (AUC sur données mises de côté) : **{AUC:.3f}** (0,5 = hasard).",
    "",
    "## Question 1 - L'absentéisme baisse-t-il ? Partout pareil ?",
    "",
    "### Par année",
    md_table(q1_tot, {"taux_pct": "{:.2f}", "ic95_bas_pct": "{:.2f}", "ic95_haut_pct": "{:.2f}"}),
    "",
    "### Par clinique et par année",
    md_table(q1_cli, {"taux_pct": "{:.2f}", "ic95_bas_pct": "{:.2f}", "ic95_haut_pct": "{:.2f}"}),
    "",
    "### Par spécialité et par année",
    md_table(q1_spe, {"taux_pct": "{:.2f}", "ic95_bas_pct": "{:.2f}", "ic95_haut_pct": "{:.2f}"}),
    "",
    "### 2024 contre 2025 : l'écart dépasse-t-il le hasard ?",
    md_table(q1_tests, {"taux_2024_pct": "{:.2f}", "taux_2025_pct": "{:.2f}", "ecart_pts": "{:+.2f}", "p_value": "{:.4g}"}),
    "",
    "![évolution mensuelle](q1_evolution_mensuelle.png)",
    "",
    "## Question 2 - Quels facteurs sont associés aux absences ?",
    "",
    "### Facteurs classés par importance (tous facteurs pris ensemble)",
    "chi2 = de combien le modèle se dégrade si on retire le facteur ; plus il est grand, plus le facteur compte.",
    md_table(imp[["rang", "facteur", "ddl", "chi2", "p_value"]], {"chi2": "{:.1f}", "p_value": "{:.4g}"}),
    "",
    "### Odds ratios du modèle",
    "Lecture : 1,30 = 30 % de cotes d'absence en plus que la modalité de référence, à autres facteurs égaux ; 0,70 = 30 % en moins.",
    md_table(orr[orr["facteur"] != "Mois de l'année"], {"odds_ratio": "{:.2f}", "ic95_bas": "{:.2f}", "ic95_haut": "{:.2f}", "p_value": "{:.4g}"}),
    "",
    "![odds ratios](q2_modele_odds_ratios.png)",
    "",
    "![taux par facteur](q2_taux_par_facteur.png)",
    "",
    "## Limites à écrire dans ta restitution",
    "- **Association n'est pas causalité** : un facteur peut en cacher un autre (c'est pourquoi on regarde le modèle complet).",
    "- **Rappels** : le programme n'existe qu'à partir de certaines dates et dans certaines cliniques. Son effet réel se mesure à l'étape 5 (clinique témoin), pas ici.",
    "- **Historique du patient** : les données commencent en 2024, donc un patient « premier rendez-vous observé » peut avoir déjà eu des absences avant.",
    "- Seuls les rendez-vous honorés ou absents sont analysés ; les annulations sont traitées à part.",
    "- Un patient peut avoir plusieurs rendez-vous : ses résultats se ressemblent, donc les intervalles de confiance sont un peu trop optimistes.",
    "",
]
(SORTIES / "rapport_etape4.md").write_text("\n".join(rapport), encoding="utf-8")
print("Terminé. Ouvre analyse/sorties/rapport_etape4.md")
