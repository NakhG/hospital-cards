-- Worksheet D-4 Part IV: organs acquired (line 74) must equal organs disposed
-- of (line 84) for each program. The form requires it. Warns, because a few
-- filings do not balance; fails only if the count suggests a reading error.

{{ config(warn_if = '> 0', error_if = '> 300') }}

select program_year_id, acquired, disposed
from {{ ref('fct_transplant_program_year') }}
where acquired > 0 and abs(acquired - disposed) > 0.5
