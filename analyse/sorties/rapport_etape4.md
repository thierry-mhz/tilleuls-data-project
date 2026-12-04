# Étape 4 - Évolution et facteurs d'absence (rapport généré automatiquement)

- Rendez-vous analysés (honorés ou absents) : **63971**, de 02/01/2024 à 26/12/2025.
- Taux d'absence global : **10.39 %**.
- Pouvoir de prédiction du modèle (AUC sur données mises de côté) : **0.630** (0,5 = hasard).

## Question 1 - L'absentéisme baisse-t-il ? Partout pareil ?

### Par année
| annee | absents | n | taux_pct | ic95_bas_pct | ic95_haut_pct |
|---|---|---|---|---|---|
| 2024 | 3416 | 31784 | 10.75 | 10.41 | 11.09 |
| 2025 | 3233 | 32187 | 10.04 | 9.72 | 10.38 |

### Par clinique et par année
| clinique | annee | absents | n | taux_pct | ic95_bas_pct | ic95_haut_pct |
|---|---|---|---|---|---|---|
| Clinique_Tilleuls_Centre | 2024 | 1451 | 14181 | 10.23 | 9.74 | 10.74 |
| Clinique_Tilleuls_Centre | 2025 | 1258 | 14483 | 8.69 | 8.24 | 9.16 |
| Clinique_Tilleuls_Nord | 2024 | 1069 | 8694 | 12.30 | 11.62 | 13.00 |
| Clinique_Tilleuls_Nord | 2025 | 1133 | 8591 | 13.19 | 12.49 | 13.92 |
| Clinique_Tilleuls_Sud | 2024 | 896 | 8909 | 10.06 | 9.45 | 10.70 |
| Clinique_Tilleuls_Sud | 2025 | 842 | 9113 | 9.24 | 8.66 | 9.85 |

### Par spécialité et par année
| specialite | annee | absents | n | taux_pct | ic95_bas_pct | ic95_haut_pct |
|---|---|---|---|---|---|---|
| Cardiologie | 2024 | 1159 | 12865 | 9.01 | 8.53 | 9.52 |
| Cardiologie | 2025 | 1067 | 12890 | 8.28 | 7.81 | 8.77 |
| Dermatologie | 2024 | 1105 | 7559 | 14.62 | 13.84 | 15.43 |
| Dermatologie | 2025 | 992 | 7597 | 13.06 | 12.32 | 13.83 |
| Pediatrie | 2024 | 1152 | 11360 | 10.14 | 9.60 | 10.71 |
| Pediatrie | 2025 | 1174 | 11700 | 10.03 | 9.50 | 10.59 |

### 2024 contre 2025 : l'écart dépasse-t-il le hasard ?
| perimetre | taux_2024_pct | taux_2025_pct | ecart_pts | p_value |
|---|---|---|---|---|
| TOUTES | 10.75 | 10.04 | -0.70 | 0.003573 |
| Clinique_Tilleuls_Centre | 10.23 | 8.69 | -1.55 | 7.7e-06 |
| Clinique_Tilleuls_Nord | 12.30 | 13.19 | +0.89 | 0.07851 |
| Clinique_Tilleuls_Sud | 10.06 | 9.24 | -0.82 | 0.06299 |

![évolution mensuelle](q1_evolution_mensuelle.png)

## Question 2 - Quels facteurs sont associés aux absences ?

### Facteurs classés par importance (tous facteurs pris ensemble)
chi2 = de combien le modèle se dégrade si on retire le facteur ; plus il est grand, plus le facteur compte.
| rang | facteur | ddl | chi2 | p_value |
|---|---|---|---|---|
| 1 | Délai de réservation | 6 | 219.2 | 1.566e-44 |
| 2 | Historique du patient | 3 | 191.1 | 3.603e-41 |
| 3 | Tranche d'âge | 4 | 170.6 | 7.759e-36 |
| 4 | Rappel envoyé | 2 | 99.5 | 2.433e-22 |
| 5 | Canal de réservation | 2 | 75.4 | 4.184e-17 |
| 6 | Clinique | 2 | 64.3 | 1.099e-14 |
| 7 | Type de rendez-vous | 1 | 45.6 | 1.429e-11 |
| 8 | Heure du rendez-vous | 8 | 44.6 | 4.419e-07 |
| 9 | Spécialité | 2 | 35.6 | 1.891e-08 |
| 10 | Vacances scolaires (0/1) | 1 | 33.2 | 8.436e-09 |
| 11 | Mois de l'année | 11 | 31.0 | 0.001103 |
| 12 | Jour de la semaine | 4 | 23.3 | 0.0001096 |
| 13 | Canal de contact du patient | 2 | 0.7 | 0.6955 |
| 14 | Tendance dans le temps (mois écoulés) | 1 | 0.3 | 0.6137 |

### Odds ratios du modèle
Lecture : 1,30 = 30 % de cotes d'absence en plus que la modalité de référence, à autres facteurs égaux 
; 0,70 = 30 % en moins.
| facteur | modalite | reference | odds_ratio | ic95_bas | ic95_haut | p_value |
|---|---|---|---|---|---|---|
| Délai de réservation | 0-1 j | 8-14 j | 0.73 | 0.66 | 0.82 | 1.575e-08 |
| Délai de réservation | 2-7 j | 8-14 j | 0.91 | 0.84 | 0.99 | 0.0242 |
| Délai de réservation | 15-30 j | 8-14 j | 1.06 | 0.97 | 1.16 | 0.1732 |
| Délai de réservation | 31-60 j | 8-14 j | 1.25 | 1.14 | 1.37 | 2.308e-06 |
| Délai de réservation | 61-90 j | 8-14 j | 1.62 | 1.45 | 1.81 | 1.166e-17 |
| Délai de réservation | plus de 90 j | 8-14 j | 1.89 | 1.62 | 2.22 | 3.642e-15 |
| Jour de la semaine | Lun | Mer | 1.22 | 1.12 | 1.33 | 2.777e-06 |
| Jour de la semaine | Mar | Mer | 1.09 | 1.01 | 1.19 | 0.03596 |
| Jour de la semaine | Jeu | Mer | 1.09 | 1.00 | 1.19 | 0.03978 |
| Jour de la semaine | Ven | Mer | 1.14 | 1.04 | 1.25 | 0.004554 |
| Heure du rendez-vous | 8 | 10 | 1.25 | 1.14 | 1.38 | 2.114e-06 |
| Heure du rendez-vous | 9 | 10 | 1.00 | 0.91 | 1.10 | 0.9601 |
| Heure du rendez-vous | 11 | 10 | 1.07 | 0.97 | 1.18 | 0.1585 |
| Heure du rendez-vous | 12 | 10 | 1.16 | 1.05 | 1.27 | 0.003261 |
| Heure du rendez-vous | 14 | 10 | 1.27 | 1.13 | 1.42 | 6.012e-05 |
| Heure du rendez-vous | 15 | 10 | 1.09 | 0.97 | 1.23 | 0.1379 |
| Heure du rendez-vous | 16 | 10 | 1.02 | 0.91 | 1.15 | 0.7232 |
| Heure du rendez-vous | 17 | 10 | 1.15 | 1.00 | 1.32 | 0.05096 |
| Tranche d'âge | 0-17 | 50-64 | 1.07 | 0.93 | 1.24 | 0.3309 |
| Tranche d'âge | 18-29 | 50-64 | 1.46 | 1.31 | 1.64 | 2.161e-11 |
| Tranche d'âge | 30-49 | 50-64 | 1.16 | 1.06 | 1.27 | 0.001735 |
| Tranche d'âge | 65+ | 50-64 | 0.73 | 0.67 | 0.80 | 3.614e-12 |
| Type de rendez-vous | PREMIERE_CONSULTATION | SUIVI | 1.43 | 1.29 | 1.59 | 2.467e-11 |
| Canal de réservation | ACCUEIL | TELEPHONE | 0.75 | 0.67 | 0.82 | 9.041e-09 |
| Canal de réservation | EN_LIGNE | TELEPHONE | 1.11 | 1.05 | 1.17 | 0.0004833 |
| Spécialité | Dermatologie | Cardiologie | 1.27 | 1.17 | 1.37 | 3.944e-09 |
| Spécialité | Pediatrie | Cardiologie | 1.14 | 0.99 | 1.33 | 0.07729 |
| Clinique | Clinique_Tilleuls_Nord | Clinique_Tilleuls_Centre | 1.26 | 1.18 | 1.35 | 3.266e-12 |
| Clinique | Clinique_Tilleuls_Sud | Clinique_Tilleuls_Centre | 0.97 | 0.91 | 1.04 | 0.4391 |
| Vacances scolaires (0/1) | 1 | 0 | 1.25 | 1.16 | 1.36 | 7.663e-09 |
| Rappel envoyé | EMAIL | AUCUN | 0.74 | 0.61 | 0.90 | 0.002029 |
| Rappel envoyé | SMS | AUCUN | 0.61 | 0.55 | 0.67 | 2.785e-22 |
| Canal de contact du patient | AUCUN | SMS | 0.97 | 0.89 | 1.07 | 0.5797 |
| Canal de contact du patient | EMAIL | SMS | 1.02 | 0.94 | 1.11 | 0.5697 |
| Historique du patient | 2_Déjà venu, 0 absence | 1_Premier rdv observé | 0.95 | 0.86 | 1.05 | 0.2863 |
| Historique du patient | 3_Une absence passée | 1_Premier rdv observé | 1.34 | 1.20 | 1.49 | 1.556e-07 |
| Historique du patient | 4_Plusieurs absences passées | 1_Premier rdv observé | 1.71 | 1.51 | 1.94 | 3.562e-17 |
| Tendance | par mois écoulé |  | 1.00 | 1.00 | 1.01 | 0.6137 |

![odds ratios](q2_modele_odds_ratios.png)

![taux par facteur](q2_taux_par_facteur.png)

## Limites à écrire dans ta restitution
- **Association n'est pas causalité** : un facteur peut en cacher un autre (c'est pourquoi on regarde le modèle complet).
- **Rappels** : le programme n'existe qu'à partir de certaines dates et dans certaines cliniques. Son effet réel se mesure à l'étape 5 (clinique témoin), pas ici.
- **Historique du patient** : les données commencent en 2024, donc un patient « premier rendez-vous observé » peut avoir déjà eu des absences avant.
- Seuls les rendez-vous honorés ou absents sont analysés ; les annulations sont traitées à part.
- Un patient peut avoir plusieurs rendez-vous : ses résultats se ressemblent, donc les intervalles de confiance sont un peu trop optimistes.
