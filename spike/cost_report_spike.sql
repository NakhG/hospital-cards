-- Cost report ingestion spike, FY2022.
-- Run with the DuckDB CLI from a folder holding the unzipped HOSP10FY2022.ZIP
-- and CostReport_2022_Final.csv:
--   duckdb spike.duckdb < cost_report_spike.sql

create or replace table rpt as
select * from read_csv('HOSP10_2022_rpt.csv', header = false, all_varchar = true,
  names = ['rpt_rec_num','prvdr_ctrl_type_cd','prvdr_num','npi','rpt_stus_cd',
           'fy_bgn_dt','fy_end_dt','proc_dt','initl_rpt_sw','last_rpt_sw',
           'trnsmtl_num','fi_num','adr_vndr_cd','fi_creat_dt','util_cd',
           'npr_dt','spec_ind','fi_rcpt_dt']);

create or replace table nmrc as
select * from read_csv('HOSP10_2022_nmrc.csv', header = false,
  columns = {'rpt_rec_num':'VARCHAR','wksht_cd':'VARCHAR','line_num':'VARCHAR',
             'clmn_num':'VARCHAR','itm_val_num':'DOUBLE'});

-- One row per report. Each field is one worksheet / line / column cell.
create or replace table key_figures as
select
  r.prvdr_num, r.rpt_rec_num, r.fy_bgn_dt, r.fy_end_dt,
  -- Worksheet S-3 Part I, line 14: hospital totals
  max(case when wksht_cd='S300001' and line_num='01400' and clmn_num='00200' then itm_val_num end) as beds,
  max(case when wksht_cd='S300001' and line_num='01400' and clmn_num='00800' then itm_val_num end) as total_days,
  max(case when wksht_cd='S300001' and line_num='01400' and clmn_num='01500' then itm_val_num end) as discharges,
  -- Worksheet G-3: statement of revenues and expenses
  max(case when wksht_cd='G300000' and line_num='00100' and clmn_num='00100' then itm_val_num end) as total_patient_rev,
  max(case when wksht_cd='G300000' and line_num='00300' and clmn_num='00100' then itm_val_num end) as net_patient_rev,
  max(case when wksht_cd='G300000' and line_num='00400' and clmn_num='00100' then itm_val_num end) as total_opex,
  max(case when wksht_cd='G300000' and line_num='02900' and clmn_num='00100' then itm_val_num end) as net_income,
  -- Worksheet A, column 7: supply-chain cost centers (not in the CMS summary file)
  max(case when wksht_cd='A000000' and line_num='07100' and clmn_num='00700' then itm_val_num end) as med_supplies,
  max(case when wksht_cd='A000000' and line_num='07200' and clmn_num='00700' then itm_val_num end) as implants,
  max(case when wksht_cd='A000000' and line_num='07300' and clmn_num='00700' then itm_val_num end) as drugs,
  -- Worksheet S-10, line 30
  max(case when wksht_cd='S100000' and line_num='03000' and clmn_num='00100' then itm_val_num end) as uncomp_care_cost
from rpt r join nmrc n using (rpt_rec_num)
group by all;

-- Reconciliation against the CMS summary file. Expect zero in "differ".
create or replace table puf as select * from read_csv('CostReport_2022_Final.csv');

with j as (
  select k.*,
    p."Number of Beds" as p_beds,
    p."Total Discharges (V + XVIII + XIX + Unknown)" as p_disch,
    p."Total Patient Revenue" as p_tpr,
    p."Net Patient Revenue" as p_npr,
    p."Less Total Operating Expense" as p_opex,
    p."Net Income" as p_ni,
    p."Cost of Uncompensated Care" as p_uc
  from key_figures k
  join puf p on cast(p.rpt_rec_num as varchar) = k.rpt_rec_num
)
select 'beds' as field, count(*) filter (where beds = p_beds) as exact, count(*) filter (where beds is distinct from p_beds) as differ from j
union all select 'discharges', count(*) filter (where discharges = p_disch), count(*) filter (where discharges is distinct from p_disch) from j
union all select 'total_patient_rev', count(*) filter (where total_patient_rev = p_tpr), count(*) filter (where total_patient_rev is distinct from p_tpr) from j
union all select 'net_patient_rev', count(*) filter (where net_patient_rev = p_npr), count(*) filter (where net_patient_rev is distinct from p_npr) from j
union all select 'total_opex', count(*) filter (where total_opex = p_opex), count(*) filter (where total_opex is distinct from p_opex) from j
union all select 'net_income', count(*) filter (where net_income = p_ni), count(*) filter (where net_income is distinct from p_ni) from j
union all select 'uncomp_care_cost', count(*) filter (where uncomp_care_cost = p_uc), count(*) filter (where uncomp_care_cost is distinct from p_uc) from j;

-- Coverage of the supply-chain lines.
select count(*) as reports, count(med_supplies) as has_supplies,
       count(implants) as has_implants, count(drugs) as has_drugs
from key_figures;
