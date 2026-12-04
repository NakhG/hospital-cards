# Decisions

What was excluded, withdrawn or reframed, and why, so the same dead ends are not walked twice. Details are in the probes named.

## The supply benchmark
- **Lead measure.** The supply benchmark rests on a service-mix model with a booking-proof check, not peer gaps on single cost-report lines (`probes/benchmark_probe.py`). Peer-gap dollars summed nationally ($29.8B) were dropped: half of hospitals sit above a median by construction, and booking drives part of each gap.
- **Drug dollars.** These are shown only as a count of hospitals: public data cannot separate drug spend from outpatient infusion, specialty pharmacy or 340B volume.
- **Turnarounds.** Hospitals closing a gap to peers were withdrawn: the closing rate matched what noise produces, and the named examples were denominator jumps or reclassification.

## Systems, buyers and organs
- **The systems finding.** Narrowed and taken off the lead. Systems explain about a fifth of booking-proof cost variation beyond nearby hospitals in other systems: real, but too modest to lead with. The level claim (system hospitals spend less) was selection.
- **Buyers.** "Four times as often" was withdrawn: the follow-up spans were unequal. On matched spans the difference is too small to call. What holds is that sold hospitals were weaker before the sale.
- **Procurement organizations.** The organization's effect on transplant cost was withdrawn: it came from children's hospitals and does not hold for adult programs.

## Makers and the stress test
- **Device makers.** Recall rates against peer makers were withdrawn: the product-line denominator is uneven across makers.
- **The stress-test offset.** "Closing part of the supply gap would cover the hit" was removed: on the booking-proof flag, it covered no hospital.

## Margin and Medicaid
- **Margin basis.** Total margin is the default, with patient-care margin available as an option, because lenders and boards read total margin.
- **The Medicaid cut.** It is scaled by state from KFF's allocation of CBO's estimates. Only the ranking between states is used, not the level.

## Price transparency files (December 2026)
- Splitting the implant spread into price and use from price-transparency files was withdrawn before publication: the price index was mostly each hospital's cost-to-charge ratio (correlation 0.78), because a system's chargemaster barely differs by hospital. Invoice prices are needed and are not public.
- Commercial implant payment as a multiple of estimated cost (median 3.1x at CommonSpirit) is not published: across hospitals it is driven by the cost-to-charge ratio (correlation -0.85). What holds is narrower: where implants are paid separately, commercial payers pay roughly 40% to 95% of the gross charge.
- "Commercial case rates for device-heavy DRGs sit below Medicare because implants are carved out" was withdrawn before publication. Low rates came from Medi-Cal plans and medical groups filed under commercial plan names; national carriers pay about 2.0x to 2.3x Medicare on the same DRGs.
- The spread between national carriers at one hospital was not published. Matched like for like (broad products, carriers as companies, audited hospital matches), the highest carrier pays a median 1.30x the lowest at 18 hospitals in two systems, as a single hospital-wide rate rather than anything specific to devices. That is in line with published research and too thin to add to it (probes/hpt_carrier_spread_probe.py). The first version (1.4x to 1.6x, "Blue plans lowest") came from mismatched hospitals and mixed products.

## Field guide to price files: pooled "cleaning ladder" withdrawn before publication (December 2026)
The first draft showed a commercial DRG 470 rate moving from 1.68x to 2.40x Medicare as five filters were applied. The methods review showed the move was mostly a shift in system mix (the filters removed mostly CommonSpirit rows; within Providence the rate barely moved). The published guide reports by system and payer class instead, against 2024 Medicare claims, leads with national and Blue carriers where rates are marked in use (2.46x in both systems), and drops the shared-figure and DRG-weight patterns as weak or obvious. Hospital matching was made deterministic and seven more sibling-campus matches rejected.

## Implant memo restated on inpatient + outpatient cost (December 2026)
The memo first reported hospitals in the same system 1.47x apart (75th over 25th percentile) on Medicare inpatient implant cost. Adding outpatient implant cost (Worksheet D Part V line 72) against CMS's outpatient device offsets gives 1.31x to 1.33x, below the 1.4x bar set in advance (THESIS_LOG T6). About a third of the drop is noise in one year of inpatient cases (two-year inpatient: 1.40x); the rest is averaging two partly independent settings. The headline moved to dollars: about $799M of Medicare implant cost above each system's best quarter, about 10% of cost (inpatient alone on the same hospitals: $563M). After practitioner review, hospitals with a combined ratio under 0.4 (14, implants booked on other lines) are left out; they had set Intermountain's best quarter. Within-system spread 1.31x.

## Contracting out housekeeping and dietary (December 2026)
The test was set up to ask whether hospitals that move housekeeping or dietary to a contractor see that service's cost fall (probes/contracting_switch_probe.py). The first run showed housekeeping cost per adjusted patient day up 6.5% and about $112K a year. Neither figure was published. The methods review found that about 40% of the rise came from falling patient days (housekeeping cost follows space), that controls were unbalanced on ownership and region, and that the interval ignored noise in the control medians. On the revised test (the hospital's own housekeeping allocation statistic, controls matched on ownership and region, a bootstrap over whole hospitals) the rise is about 4% and about $67K a year at the median switcher. It is concentrated at for-profit hospitals and at hospitals that contracted out dietary at the same time. Dietary shows no detectable change. The page reports this as an association with no vendor named. Related-party contracts (Worksheet A-8-1) and cleaning quality were not checked.

## Inventory going into COVID (December 2026)
Tested whether hospitals with the fewest inventory days at the end of FY2019 saw supply and drug spending per case rise more through FY2021 (probes/lean_covid_probe.py, set in advance). They did not: -0.4 points, interval within about 2 points. Published as a bounded null, with "ran lean" replaced by "fewest days on their own books" after practitioner review, because system warehouses and consignment keep stock off a hospital's books. A slope across all inventory levels (+1.7% per doubling) was not published: the same slope runs the other way before 2020, so it is reversion. A split by fiscal year end (June year ends +2.9%, December -2.3%) was not set in advance and is held as a follow-up.
