{# Table de faits : UNE ligne par rendez-vous nettoyé. Les règles métier sont écrites ICI, une fois pour toutes. #}
with r as (
    select * from {{ ref('stg_rdv_propre') }}
),

remplaces as (
    -- un rendez-vous annulé est "réattribué" si une autre ligne déclare le remplacer
    select distinct id_rdv_remplace as id_rendez_vous
    from r
    where id_rdv_remplace is not null
),

ev as (
    -- événements validés (seeds/evenements_valides.csv) qui touchent ce rendez-vous
    {{ evenements_par_cle('r', 'id_rendez_vous', 'b.date_heure_rendez_vous::date') }}
)

select
    r.id_rendez_vous,
    r.id_creneau,
    r.id_patient_fictif,
    r.clinique,
    r.specialite,
    r.id_medecin,

    r.date_heure_rendez_vous::date                                     as date_rdv,
    extract(hour from r.date_heure_rendez_vous)::int                   as heure_rdv,
    r.date_heure_rendez_vous,
    r.date_reservation,
    r.delai_reservation_jours,
    case
        when r.delai_reservation_jours <= 1  then '1_0-1 j'
        when r.delai_reservation_jours <= 7  then '2_2-7 j'
        when r.delai_reservation_jours <= 14 then '3_8-14 j'
        when r.delai_reservation_jours <= 30 then '4_15-30 j'
        when r.delai_reservation_jours <= 60 then '5_31-60 j'
        when r.delai_reservation_jours <= 90 then '6_61-90 j'
        else '7_plus de 90 j'
    end                                                                as tranche_delai,
    r.canal_reservation,
    r.type_rdv,
    r.rappel_envoye,
    r.date_heure_annulation,
    r.statut,
    r.est_reattribution::boolean                                       as est_une_reattribution,
    r.id_rdv_remplace,

    -- indicateurs 0/1 : on les additionne dans Power BI, rien à recalculer
    (r.statut = 'HONORE')::int                                         as est_honore,
    (r.statut = 'ABSENT')::int                                         as est_absent,
    (r.statut = 'ANNULE_PATIENT_TARDIF')::int                          as est_annule_patient_tardif,
    (r.statut = 'ANNULE_PATIENT_ANTICIPE')::int                        as est_annule_patient_anticipe,
    (r.statut = 'ANNULE_CLINIQUE')::int                                as est_annule_clinique,
    (r.statut in ('HONORE', 'ABSENT'))::int                            as est_dans_base_absence,
    (r.statut in ('HONORE', 'ABSENT', 'ANNULE_PATIENT_TARDIF'))::int   as est_dans_base_perdus,
    (r.statut in ('ABSENT', 'ANNULE_PATIENT_TARDIF'))::int             as est_creneau_perdu,

    -- le créneau annulé a-t-il retrouvé preneur ?
    (rp.id_rendez_vous is not null)::int                               as est_reattribue,
    ((r.statut in ('ABSENT', 'ANNULE_PATIENT_TARDIF')) and rp.id_rendez_vous is null)::int as est_creneau_perdu_net,

    -- programme de rappels de la clinique
    case
        when c.date_debut_rappels_sms is null                          then 'SANS_PROGRAMME'
        when r.date_heure_rendez_vous::date >= c.date_debut_rappels_sms then 'APRES_DEBUT'
        else 'AVANT_DEBUT'
    end                                                                as periode_programme_rappels,

    ev.evenements,
    coalesce(ev.est_a_exclure_des_kpi, 0)                              as est_a_exclure_des_kpi,

    s.tarif_moyen_hypothese_eur,
    case when r.statut in ('ABSENT', 'ANNULE_PATIENT_TARDIF') and rp.id_rendez_vous is null
         then s.tarif_moyen_hypothese_eur else 0 end                   as recette_perdue_nette_eur
from r
left join remplaces rp on rp.id_rendez_vous = r.id_rendez_vous
left join ev on ev.id_rendez_vous = r.id_rendez_vous
left join {{ ref('dim_clinique') }} c on c.clinique = r.clinique
left join {{ ref('dim_specialite') }} s on s.specialite = r.specialite
