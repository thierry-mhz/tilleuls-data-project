{# Capacité : UNE ligne par créneau ouvert. Répond à "combien de créneaux sont réellement utilisés ?" #}
with agg as (
    select
        id_creneau,
        count(*)                                           as n_lignes,
        count(*) filter (where not est_une_reattribution)  as n_originaux,
        count(*) filter (where est_une_reattribution)      as n_reattributions,
        count(*) filter (where statut = 'HONORE')          as n_honore,
        count(*) filter (where statut = 'ABSENT')          as n_absent
    from {{ ref('fct_rendez_vous') }}
    group by 1
),
quarantaine as (
    select id_creneau, count(*) as n_quarantaine
    from {{ ref('rdv_quarantaine') }}
    group by 1
),

creneaux as (
    select * from {{ ref('stg_creneaux') }}
),

ev as (
    -- événements validés (seeds/evenements_valides.csv) qui touchent ce créneau
    {{ evenements_par_cle('creneaux', 'id_creneau', 'b.date_heure_creneau::date') }}
)

select
    c.id_creneau,
    c.clinique,
    c.specialite,
    c.id_medecin,
    c.date_heure_creneau::date                                   as date_creneau,
    extract(hour from c.date_heure_creneau)::int                 as heure_creneau,
    coalesce(a.n_lignes, 0)                                      as n_lignes,
    coalesce(a.n_reattributions, 0)                              as n_reattributions,
    (coalesce(a.n_originaux, 0) + coalesce(q.n_quarantaine, 0) > 0)::int as est_reserve_initialement,
    case
        when coalesce(a.n_honore, 0) > 0   then 'HONORE'
        when coalesce(a.n_absent, 0) > 0   then 'ABSENT'
        when coalesce(a.n_lignes, 0) > 0   then 'ANNULE_SANS_REATTRIBUTION'
        when coalesce(q.n_quarantaine, 0) > 0 then 'A_VERIFIER'
        else 'NON_RESERVE'
    end                                                          as issue_finale,
    ev.evenements,
    coalesce(ev.est_a_exclure_des_kpi, 0)                        as est_a_exclure_des_kpi
from creneaux c
left join ev on ev.id_creneau = c.id_creneau
left join agg a on a.id_creneau = c.id_creneau
left join quarantaine q on q.id_creneau = c.id_creneau
