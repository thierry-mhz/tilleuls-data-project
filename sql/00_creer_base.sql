-- À exécuter UNE fois, connecté à la base "postgres" (pas à "tilleuls").
-- Dans psql :  \i sql/00_creer_base.sql
-- TEMPLATE template0 : évite l'erreur "incompatible with the encoding of the template database"
-- quand PostgreSQL a été installé avec un encodage Windows (WIN1252) au lieu d'UTF8.
CREATE DATABASE tilleuls TEMPLATE template0 ENCODING 'UTF8';
