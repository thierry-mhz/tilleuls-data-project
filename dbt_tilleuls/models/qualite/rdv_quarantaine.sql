{# Les lignes mises de côté, avec la raison. À montrer au client : "voici ce qu'on n'a pas pu fiabiliser". #}
select
    id_rendez_vous, motif_rejet,
    id_creneau, id_patient_brut, clinique_brute, specialite, id_medecin,
    date_reservation, date_heure_rendez_vous, date_heure_annulation, statut_brut
from {{ ref('rdv_decisions') }}
where decision = 'REJETE'
