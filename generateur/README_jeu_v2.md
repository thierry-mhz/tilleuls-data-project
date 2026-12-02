# Jeu de données v2 - Clinique des Tilleuls (100 % synthétique)

Aucune donnée réelle : tout est fabriqué par `generer_jeu_v2.py` à partir de `parametres_simulation.json`.
Les effets décrits dans ce jeu sont des **hypothèses de simulation**, pas des résultats réels.

## Règle du jeu (anti-spoiler)
- Analyse d'abord les fichiers de `donnees_v2/` (hors dossier `verite_terrain/`).
- Ne regarde `verite_terrain/` et `parametres_simulation.json` qu'**après** ta propre analyse : ils contiennent les effets cachés.
  Ils servent à vérifier que ton analyse retrouve bien la réalité (`controle_v2.py`, bloc D).

## Contenu de `donnees_v2/`
| Fichier | Rôle | Lignes (env.) |
|---|---|---|
| `fact_rendez_vous.csv` | **Table brute à nettoyer** : rendez-vous 2024-2025, avec anomalies injectées | 70 929 |
| `creneaux_ouverts.csv` | Capacité : tous les créneaux ouverts (médecin, date, heure) | 77 130 |
| `dim_clinique.csv` | 3 cliniques, date de début du programme de rappels | 3 |
| `dim_specialite.csv` | 3 spécialités, durée de créneau, **tarif moyen (hypothèse)** | 3 |
| `dim_medecin.csv` | 10 médecins | 10 |
| `dim_patient.csv` | Patients fictifs : tranche d'âge, clinique principale, canal de contact | ~17 000 |
| `dim_calendrier.csv` | Jours, fériés, vacances scolaires zone C | 731 |
| `fermetures_cliniques.csv` | Fermetures (étés, ponts, fin d'année) | 9 |
| `conges_medecins.csv` | Congés des médecins | 60 |
| `catalogue_anomalies.csv` | Liste des anomalies injectées (pour mesurer ton nettoyage) | 977 |

### Dictionnaire de `fact_rendez_vous.csv`
| Colonne | Sens |
|---|---|
| `id_rendez_vous` | Identifiant (RDV-0000001...). Doit être unique |
| `id_creneau` | Créneau concerné. Un créneau annulé puis ré-attribué apparaît 2 fois |
| `id_patient_fictif` | Format attendu `PAT-NNNNN` |
| `clinique`, `specialite`, `id_medecin` | Lieu, discipline, médecin |
| `date_reservation` | Jour où le rendez-vous a été pris |
| `canal_reservation` | EN_LIGNE, TELEPHONE, ACCUEIL |
| `date_heure_rendez_vous` | Début du créneau |
| `type_rdv` | PREMIERE_CONSULTATION ou SUIVI |
| `rappel_envoye` | SMS, EMAIL ou AUCUN (rappel envoyé 72 h avant) |
| `date_heure_annulation` | Vide sauf si annulé |
| `statut` | HONORE, ABSENT, ANNULE_PATIENT_TARDIF, ANNULE_PATIENT_ANTICIPE, ANNULE_CLINIQUE |
| `est_reattribution` | 1 si le créneau a été re-réservé après une annulation |
| `id_rdv_remplace` | Rendez-vous annulé que cette ligne remplace |

## Règles métier (identiques à la v1, mais **calculées**)
- Annulation patient **tardive** = moins de 48 h avant le rendez-vous (jour même inclus) ; **anticipée** = 48 h ou plus.
  Le statut se déduit désormais de `date_heure_annulation` : ce n'est plus un artefact de la date de réservation.
- Taux d'absence = ABSENT / (HONORE + ABSENT)
- Taux de créneaux perdus = (ABSENT + ANNULE_PATIENT_TARDIF) / (HONORE + ABSENT + ANNULE_PATIENT_TARDIF)
- Un créneau ré-attribué n'est pas perdu : la ligne d'origine reste annulée, une nouvelle ligne la remplace.

## Pistes d'enquête (sans les réponses)
1. L'absentéisme est-il en baisse ? Est-ce partout pareil ? Que cache la moyenne ?
2. Quels facteurs sont associés aux absences (délai de réservation, jour, heure, âge, type de rendez-vous, canal, période...) ? Lesquels sont solides une fois combinés ?
3. Un programme de rappels a été déployé par étapes : a-t-il marché ? Comment le montrer proprement (avant/après naïf vs clinique témoin) ?
4. Le programme a-t-il des effets secondaires visibles sur les annulations ?
5. Deux jours/périodes sortent de l'ordinaire : lesquels, pourquoi, et faut-il les garder dans les KPI ?
6. Combien de créneaux et de recettes (tarifs = hypothèse) sont perdus, et quelle part est récupérée par la ré-attribution ?
7. Quelle est la qualité du fichier brut ? Chaque anomalie trouvée doit être cataloguée, corrigée ou écartée, et chiffrée.

## Régénérer / contrôler
```
pip install numpy pandas
python generer_jeu_v2.py --params parametres_simulation.json --sortie donnees_v2
python controle_v2.py --dossier donnees_v2 --v1 donnees_essai_rendez_vous_2025.csv
```
Mêmes versions de numpy/pandas + même graine = fichiers identiques (vérifié par empreinte SHA-256 sur deux exécutions).
`controle_v2.py` : (A) retrouve les totaux de contrôle de la v1, (B) vérifie les invariants du fichier propre, (C) mesure la détection d'anomalies par des règles simples, (D) retrouve l'effet des rappels par différence-de-différences.

## À savoir
- Anomalies : le catalogue liste la ligne modifiée ; pour `CONFLIT_PATIENT`, une règle de détection signale les deux lignes en conflit, d'où une précision de 50 % normale.
- Vacances scolaires zone C : dates recoupées sur plusieurs sources (voir `parametres_simulation.json`) ; la reprise d'été est déduite de la rentrée.
- Tarifs par spécialité : hypothèses pédagogiques, à ne pas présenter comme des chiffres réels.
- Les CSV sont en UTF-8 avec BOM (ouverture directe dans Excel et Power BI).
