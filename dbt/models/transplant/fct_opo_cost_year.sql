-- What independent organ procurement organizations spend, one row per OPO cost
-- report (form CMS-216-94, HCRIS "OPO94", periods from October 2018).
--
-- Cells (Provider Reimbursement Manual Part II, chapter 33):
--   Worksheet B, column 11 (total after overhead allocation): line 3 kidney,
--     5 liver, 6 heart, 7 pancreas, 8 lung, 9 other acquisitions, 16 total.
--   Worksheet S-1 Part I: line 1 kidneys retrieved, line 2 nonviable, line 3
--     viable (column 3 is the total of local and imported); line 4 exported.
--     Lines 8.01 liver, 8.02 pancreas, 8.04 heart, 8.09 lung: column 1 total,
--     column 2 nonviable, column 3 payment received.
-- Cost per viable organ = organ acquisition cost / (total - nonviable).
-- opo_code comes from the seed opo_cost_crosswalk (state and name matched, checked
-- by hand); hospital-based OPOs do not file this form.

with rpt as (
    select c0 as rpt_rec_num, c2 as opo_ccn,
           strptime(c5, '%m/%d/%Y')::date as fy_begin, strptime(c6, '%m/%d/%Y')::date as fy_end,
           cast(regexp_extract(filename, '(\d{4})_rpt', 1) as integer) as file_year
    from read_csv('{{ var("data_dir") }}/raw/opo_cost/OPO94_*_rpt.csv', header = false, all_varchar = true, filename = true,
                  names = ['c0','c1','c2','c3','c4','c5','c6','c7','c8','c9','c10','c11','c12','c13','c14','c15','c16','c17'])
),

nmrc as (
    select c0 as rpt_rec_num, c1 as wksht, c2 as line_num, c3 as clmn_num, try_cast(c4 as double) as value
    from read_csv('{{ var("data_dir") }}/raw/opo_cost/OPO94_*_nmrc.csv', header = false, all_varchar = true,
                  names = ['c0','c1','c2','c3','c4'])
),

cells as (
    select
        rpt_rec_num,
        max(value) filter (where wksht = 'B000000' and line_num = '00300' and clmn_num = '01100') as kidney_cost,
        max(value) filter (where wksht = 'B000000' and line_num = '00500' and clmn_num = '01100') as liver_cost,
        max(value) filter (where wksht = 'B000000' and line_num = '00600' and clmn_num = '01100') as heart_cost,
        max(value) filter (where wksht = 'B000000' and line_num = '00700' and clmn_num = '01100') as pancreas_cost,
        max(value) filter (where wksht = 'B000000' and line_num = '00800' and clmn_num = '01100') as lung_cost,
        max(value) filter (where wksht = 'B000000' and line_num = '01600' and clmn_num = '01100') as total_cost,
        max(value) filter (where wksht = 'S100001' and line_num = '00100' and clmn_num = '00300') as kidneys_retrieved,
        max(value) filter (where wksht = 'S100001' and line_num = '00200' and clmn_num = '00300') as kidneys_nonviable,
        max(value) filter (where wksht = 'S100001' and line_num = '00300' and clmn_num = '00300') as kidneys_viable,
        max(value) filter (where wksht = 'S100001' and line_num = '00400' and clmn_num = '00300') as kidneys_exported,
        max(value) filter (where wksht = 'S100001' and line_num = '00801' and clmn_num = '00100') as livers_retrieved,
        max(value) filter (where wksht = 'S100001' and line_num = '00801' and clmn_num = '00200') as livers_nonviable,
        max(value) filter (where wksht = 'S100001' and line_num = '00804' and clmn_num = '00100') as hearts_retrieved,
        max(value) filter (where wksht = 'S100001' and line_num = '00804' and clmn_num = '00200') as hearts_nonviable,
        max(value) filter (where wksht = 'S100001' and line_num = '00809' and clmn_num = '00100') as lungs_retrieved,
        max(value) filter (where wksht = 'S100001' and line_num = '00809' and clmn_num = '00200') as lungs_nonviable
    from nmrc
    group by 1
)

select
    r.opo_ccn,
    x.opo_code,
    r.file_year,
    r.fy_begin,
    r.fy_end,
    (r.fy_end - r.fy_begin + 1) < 360                                           as is_partial_year,
    c.*  exclude (rpt_rec_num),
    c.kidney_cost / nullif(c.kidneys_viable, 0)                                 as cost_per_viable_kidney,
    c.liver_cost / nullif(c.livers_retrieved - coalesce(c.livers_nonviable, 0), 0) as cost_per_viable_liver,
    c.heart_cost / nullif(c.hearts_retrieved - coalesce(c.hearts_nonviable, 0), 0) as cost_per_viable_heart,
    c.lung_cost / nullif(c.lungs_retrieved - coalesce(c.lungs_nonviable, 0), 0)   as cost_per_viable_lung
from rpt r
join cells c using (rpt_rec_num)
left join {{ ref('opo_cost_crosswalk') }} x on x.opo_ccn = r.opo_ccn
where substr(r.opo_ccn, 3, 1) = 'P'
