-- À exécuter connecté à la base "tilleuls".  Dans psql :  \c tilleuls  puis  \i sql/01_creer_schemas.sql
-- Trois zones, comme dans l'architecture :
--   raw      = le brut, copié tel quel (aucune correction)
--   staging  = nettoyé (dbt, étape 2)
--   marts    = prêt pour l'analyse et Power BI (dbt, étape 3)
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS marts;
