{# Par défaut dbt colle le nom du schéma de base devant (public_staging).
   Ici on veut des noms propres : staging, qualite, marts. #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
