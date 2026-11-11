{#
  Firm name cleaning for the device maker domain, the same rule as clean() in
  probes/supplier_match_probe.py: upper case, "&" to AND, drop any " - location"
  tail, punctuation to spaces, then drop legal forms and filler tokens.
#}
{% macro devices_clean_firm(col) %}
array_to_string(
    list_filter(
        string_split_regex(
            regexp_replace(
                string_split_regex(replace(upper(coalesce({{ col }}, '')), '&', ' AND '), '\s+-\s+')[1],
                '[^A-Z0-9 ]', ' ', 'g'),
            ' +'),
        lambda t: t <> '' and not list_contains(
            ['INC', 'INCORPORATED', 'CORP', 'CORPORATION', 'LLC', 'LP', 'LLP', 'LTD', 'LIMITED', 'CO', 'COMPANY',
             'GMBH', 'AG', 'SA', 'SAS', 'SARL', 'BV', 'NV', 'KG', 'PLC', 'PTY', 'SPA', 'SRL', 'AB', 'AS', 'OY', 'KK', 'SE',
             'USA', 'US', 'THE', 'OF', 'SUBSIDIARIES', 'SUBSIDIARY', 'DBA'], t)),
    ' ')
{% endmacro %}
