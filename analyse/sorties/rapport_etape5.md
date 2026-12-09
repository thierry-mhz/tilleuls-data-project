# Étape 5 - Effet du programme de rappels (rapport généré automatiquement)

- Clinique témoin (jamais de rappels) : **Nord**.
- Démarrages : **Centre** le 03/03/2025 ; **Sud** le 02/06/2025.
- Effets en **points de pourcentage** de taux d'absence (négatif = moins d'absences). Erreurs regroupées par patient.

## Question 3 - Le programme a-t-il marché ?

### Avant/après naïf contre différence-de-différences
| clinique | debut | taux_avant_pct | taux_apres_pct | naif_pts | did_pts | did_ic95_bas | did_ic95_haut | did_p_value |
|---|---|---|---|---|---|---|---|---|
| Centre | 03/03/2025 | 10.31 | 8.21 | -2.09 | -2.56 | -3.79 | -1.33 | 4.637e-05 |
| Sud | 02/06/2025 | 10.70 | 7.87 | -2.84 | -3.59 | -5.05 | -2.13 | 1.383e-06 |

![naïf contre DiD](q3_naif_vs_did.png)

### Les tendances étaient-elles parallèles AVANT le démarrage ? (condition de validité)
| clinique | test | p_value |
|---|---|---|
| Centre | avant démarrage : tous les écarts = 0 ? | 0.174 |
| Sud | avant démarrage : tous les écarts = 0 ? | 0.692 |
Un p élevé (> 0,05) ne contredit pas l'hypothèse de tendances parallèles ; un p faible l'ébranle.

![étude par mois](q3_etude_par_mois.png)

### Robustesse : les conclusions tiennent-elles si on change de méthode ?
| clinique | variante | effet_pts | ic95_bas | ic95_haut | p_value |
|---|---|---|---|---|---|
| Centre | DiD de base (clinique + mois fixés) | -2.56 | -3.79 | -1.33 | 4.637e-05 |
| Centre | DiD ajusté (+ délai, âge, type, canal, spécialité, jour, heure) | -2.56 | -3.78 | -1.34 | 3.909e-05 |
| Centre | DiD sur 12 mois avant seulement | -2.41 | -3.69 | -1.12 | 0.0002408 |
| Centre | DiD sans les 2 premiers mois (montée en charge) | -2.79 | -4.13 | -1.45 | 4.484e-05 |
| Centre | PLACEBO : faux démarrage 6 mois plus tôt (devrait être ~0) | +0.20 | -1.37 | +1.77 | 0.8018 |
| Sud | DiD de base (clinique + mois fixés) | -3.59 | -5.05 | -2.13 | 1.383e-06 |
| Sud | DiD ajusté (+ délai, âge, type, canal, spécialité, jour, heure) | -3.46 | -4.90 | -2.01 | 2.829e-06 |
| Sud | DiD sur 12 mois avant seulement | -3.69 | -5.25 | -2.13 | 3.512e-06 |
| Sud | DiD sans les 2 premiers mois (montée en charge) | -4.21 | -5.86 | -2.57 | 5.268e-07 |
| Sud | PLACEBO : faux démarrage 6 mois plus tôt (devrait être ~0) | -0.07 | -1.74 | +1.60 | 0.9349 |

### SMS contre mail (comparaison interne, après démarrage, prudence)
| comparaison | odds_ratio | ic95_bas | ic95_haut | p_value | n_rdv |
|---|---|---|---|---|---|
| EMAIL contre aucun rappel | 0.81 | 0.65 | 1.00 | 0.0485 | 1711 |
| SMS contre aucun rappel | 0.65 | 0.56 | 0.76 | 3.499e-08 | 9773 |
| SMS contre mail | 0.81 | 0.67 | 0.97 | 0.02318 | 11484 |

Part des rendez-vous réellement rappelés après démarrage :
| clinique | part_rdv_rappeles_pct |
|---|---|
| Clinique_Tilleuls_Centre | 69.3 |
| Clinique_Tilleuls_Sud | 66.4 |

### Absences évitées (estimation) et scénario
| perimetre | n_rdv_concernes | absences_evitees | ic95_bas | ic95_haut | recette_hypothese_eur |
|---|---|---|---|---|---|
| Centre depuis le démarrage | 11631 | 298 | 154 | 441 | 14,081 |
| Sud depuis le démarrage | 5160 | 185 | 110 | 261 | 8,773 |
| SCÉNARIO : étendre à Nord (sur une année comme 2025, effet moyen des 2 cliniques) | 8591 | 247 | 135 | 359 | 11,693 |
Recette = absences évitées x tarif moyen d'hypothèse (47.3 EUR pour Nord). Ce sont des ordres de grandeur, pas des promesses.

## Question 4 - Effets secondaires sur les annulations
| clinique | indicateur | effet_pts | ic95_bas | ic95_haut | p_value |
|---|---|---|---|---|---|
| Centre | Part de rendez-vous ABSENTS (sur tous les rendez-vous hors annulation clinique) | -2.60 | -3.74 | -1.46 | 7.955e-06 |
| Centre | Part d'annulations patient ANTICIPÉES (48 h ou plus avant) | +2.84 | +2.04 | +3.64 | 3.325e-12 |
| Centre | Part d'annulations patient TARDIVES (moins de 48 h) | -0.17 | -0.81 | +0.47 | 0.6062 |
| Centre | Part de rendez-vous HONORÉS | -0.07 | -1.50 | +1.37 | 0.9262 |
| Centre | Taux de créneaux perdus (définition officielle) | -2.55 | -3.88 | -1.22 | 0.0001659 |
| Centre | Taux de créneaux perdus NETS (après réattribution) | -2.60 | -3.91 | -1.28 | 0.0001094 |
| Sud | Part de rendez-vous ABSENTS (sur tous les rendez-vous hors annulation clinique) | -3.57 | -4.92 | -2.21 | 2.337e-07 |
| Sud | Part d'annulations patient ANTICIPÉES (48 h ou plus avant) | +2.46 | +1.50 | +3.42 | 5.074e-07 |
| Sud | Part d'annulations patient TARDIVES (moins de 48 h) | +0.26 | -0.52 | +1.05 | 0.5098 |
| Sud | Part de rendez-vous HONORÉS | +0.84 | -0.89 | +2.57 | 0.3403 |
| Sud | Taux de créneaux perdus (définition officielle) | -3.14 | -4.73 | -1.56 | 0.000103 |
| Sud | Taux de créneaux perdus NETS (après réattribution) | -3.25 | -4.81 | -1.68 | 4.715e-05 |

![effets secondaires](q4_effets_secondaires.png)

### Répartition des statuts avant et après (en %, hors annulations décidées par la clinique)
| clinique | periode | n | HONORE | ABSENT | ANNULE_PATIENT_ANTICIPE | ANNULE_PATIENT_TARDIF |
|---|---|---|---|---|---|---|
| Centre | 12 mois avant | 15320 | 83.17 | 9.56 | 4.28 | 2.99 |
| Centre | après | 12882 | 82.88 | 7.41 | 6.80 | 2.91 |
| Sud | 12 mois avant | 9465 | 82.77 | 9.92 | 3.97 | 3.34 |
| Sud | après | 5700 | 83.40 | 7.12 | 6.25 | 3.23 |
| Nord (témoin, mêmes dates que Centre) | 12 mois avant | 9303 | 80.34 | 11.68 | 4.49 | 3.48 |
| Nord (témoin, mêmes dates que Centre) | après | 7564 | 80.53 | 12.06 | 4.09 | 3.33 |

## Limites à écrire dans ta restitution
- **Une seule clinique témoin** : si Nord a connu un événement particulier pendant la période, il fausse la comparaison.
- **Pas de tirage au sort** : les cliniques n'ont pas été choisies au hasard pour démarrer plus tôt ou plus tard.
- **Tendances parallèles** : on ne peut que vérifier qu'elles l'étaient AVANT, pas qu'elles le seraient restées APRÈS.
- **SMS contre mail** : les patients qui reçoivent un SMS ne sont pas tirés au sort, donc cette comparaison est indicative.
- **Tarifs** : hypothèses pédagogiques, pas des chiffres réels.
