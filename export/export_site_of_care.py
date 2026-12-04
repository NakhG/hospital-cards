"""Site data for the site-of-care memo: runs probes/site_of_care_probe.py with --export (writes site/data/inputs/site_of_care.json).

    python export/export_site_of_care.py
"""
import sys, pathlib, runpy
root = pathlib.Path(__file__).resolve().parent.parent
sys.argv = ["site_of_care_probe.py", "--export", str(root / "site" / "data" / "inputs" / "site_of_care.json")]
runpy.run_path(str(root / "probes" / "site_of_care_probe.py"), run_name="__main__")
