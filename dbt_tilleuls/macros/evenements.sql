{# Marque chaque ligne d'une table (rendez-vous, créneaux...) qui tombe dans un événement validé.
   Utilisation :  ev as ( {{ evenements_par_cle('r', 'id_rendez_vous', 'b.date_heure_rendez_vous::date') }} )
   `source` = nom d'un CTE qui contient clinique, id_medecin et <cle> ; `expression_date` = la date, préfixée par l'alias b.
   Une ligne peut appartenir à plusieurs événements : on AGREGE (une ligne par clé) pour ne jamais dupliquer les lignes de la table. #}
{% macro evenements_par_cle(source, cle, expression_date) %}
    select
        b.{{ cle }},
        string_agg(e.id_evenement, ' | ' order by e.id_evenement)             as evenements,
        max((e.traitement_kpi = 'EXCLURE_DES_KPI')::int)                       as est_a_exclure_des_kpi
    from {{ source }} b
    join {{ ref('dim_evenement') }} e
      on e.clinique = b.clinique
     and (e.id_medecin is null or e.id_medecin = b.id_medecin)
     and {{ expression_date }} between e.date_debut and e.date_fin
    group by b.{{ cle }}
{% endmacro %}

{# Corps du KPI mensuel. exclure = false : tous les rendez-vous (kpi_mensuel). exclure = true : sans les événements EXCLURE_DES_KPI. #}
{% macro kpi_mensuel_corps(exclure=false) %}
with rdv as (
    select
        date_trunc('month', date_rdv)::date as mois,
        clinique,
        specialite,
        {{ kpi_agg('statut') }},
        sum(est_reattribue) filter (where est_creneau_perdu = 1)       as n_perdus_reattribues,
        sum(est_creneau_perdu)                                         as n_perdus_bruts,
        sum(est_creneau_perdu_net)                                     as n_perdus_nets,
        sum(recette_perdue_nette_eur)                                  as recette_perdue_nette_eur
    from {{ ref('fct_rendez_vous') }}
    {% if exclure %}where est_a_exclure_des_kpi = 0{% endif %}
    group by 1, 2, 3
),
cap as (
    select
        date_trunc('month', date_creneau)::date as mois,
        clinique,
        specialite,
        count(*)                                             as n_creneaux_ouverts,
        sum(est_reserve_initialement)                        as n_creneaux_reserves_initialement,
        count(*) filter (where issue_finale = 'HONORE')      as n_creneaux_honores
    from {{ ref('fct_creneaux') }}
    {% if exclure %}where est_a_exclure_des_kpi = 0{% endif %}
    group by 1, 2, 3
)

select
    cap.mois,
    cap.clinique,
    cap.specialite,
    cap.n_creneaux_ouverts,
    cap.n_creneaux_reserves_initialement,
    cap.n_creneaux_honores,
    round(cap.n_creneaux_reserves_initialement::numeric / cap.n_creneaux_ouverts, 4) as taux_remplissage_initial,
    round(cap.n_creneaux_honores::numeric / cap.n_creneaux_ouverts, 4)              as taux_utilisation_effective,
    coalesce(rdv.n_rdv, 0)                       as n_rdv,
    coalesce(rdv.n_honore, 0)                    as n_honore,
    coalesce(rdv.n_absent, 0)                    as n_absent,
    coalesce(rdv.n_annule_patient_tardif, 0)     as n_annule_patient_tardif,
    coalesce(rdv.n_annule_patient_anticipe, 0)   as n_annule_patient_anticipe,
    coalesce(rdv.n_annule_clinique, 0)           as n_annule_clinique,
    rdv.taux_absence,
    rdv.taux_creneaux_perdus,
    coalesce(rdv.n_perdus_bruts, 0)              as n_creneaux_perdus_bruts,
    coalesce(rdv.n_perdus_reattribues, 0)        as n_creneaux_perdus_reattribues,
    coalesce(rdv.n_perdus_nets, 0)               as n_creneaux_perdus_nets,
    coalesce(rdv.recette_perdue_nette_eur, 0)    as recette_perdue_nette_hypothese_eur
from cap
left join rdv using (mois, clinique, specialite)
{% endmacro %}
