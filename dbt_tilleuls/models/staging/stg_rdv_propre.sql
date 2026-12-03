{# Table de rendez-vous NETTOYÉE : prête pour les règles métier et les analyses (étape 3). #}
{{ config(materialized='table') }}

select
    id_rendez_vous,
    id_creneau,
    id_patient_fictif,
    clinique,
    specialite,
    id_medecin,
    date_reservation,
    canal_reservation,
    date_heure_rendez_vous,
    type_rdv,
    rappel_envoye,
    date_heure_annulation,
    coalesce(statut_selon_48h, statut_brut)                               as statut,
    est_reattribution,
    id_rdv_remplace,
    (date_heure_rendez_vous::date - date_reservation)                     as delai_reservation_jours,
    decision                                                              as decision_nettoyage
from {{ ref('rdv_decisions') }}
where decision in ('CONSERVE', 'CORRIGE')
