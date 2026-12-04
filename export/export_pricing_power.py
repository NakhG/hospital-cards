"""Site data for generic drug pricing by maker count: runs probes/generic_pricing_power_review_probe.py with --export
(writes site/data/drugs/pricing_power.json).

    python export/export_pricing_power.py
"""
import sys, pathlib, runpy
root = pathlib.Path(__file__).resolve().parent.parent
sys.argv = ["generic_pricing_power_review_probe.py", "--export", str(root / "site" / "data" / "drugs" / "pricing_power.json")]
runpy.run_path(str(root / "probes" / "generic_pricing_power_review_probe.py"), run_name="__main__")
