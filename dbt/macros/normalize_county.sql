{% macro normalize_county(col) -%}
{#- County names differ across CMS files: "King County" against "KING", "Saint" against "ST.".
    Upper-case, drop punctuation and the county-type suffix, and spell Saint as ST. -#}
trim(regexp_replace(regexp_replace(regexp_replace(
    upper(replace({{ col }}, '.', '')),
    '\b(COUNTY|PARISH|BOROUGH|CENSUS AREA|MUNICIPALITY|CITY AND BOROUGH|MUNICIPIO)\b', '', 'g'),
    '\bSAINT\b', 'ST', 'g'),
    '[^A-Z0-9 ]', ' ', 'g'))
{%- endmacro %}
