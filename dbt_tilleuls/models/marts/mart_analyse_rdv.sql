{# Table LARGE (tout à plat) pour l'analyse statistique en Python (étape 4) : une ligne par rendez-vous
   dont l'issue est connue (honoré ou absent). #}
select
    f.id_rendez_vous,
    f.id_patient_fictif,
    f.date_heure_rendez_vous,
    f.clinique,
    f.specialite,
    f.id_medecin,
    f.date_rdv,
    c.annee,
    c.mois,
    c.jour_semaine,
    f.heure_rdv,
    c.est_vacances_scolaires,
    f.delai_reservation_jours,
    f.tranche_delai,
    f.canal_reservation,
    f.type_rdv,
    f.rappel_envoye,
    f.periode_programme_rappels,
    p.tranche_age,
    p.canal_contact,
    f.est_absent
from {{ ref('fct_rendez_vous') }} f
join {{ ref('dim_calendrier') }} c on c.date = f.date_rdv
join {{ ref('dim_patient') }} p on p.id_patient_fictif = f.id_patient_fictif
where f.est_dans_base_absence = 1
