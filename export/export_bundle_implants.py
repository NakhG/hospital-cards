"""Site data for the bundle implants memo: runs probes/bundle_implant_probe.py with --export (writes site/data/inputs/bundle_implants.json).

    python export/export_bundle_implants.py
"""
import sys, pathlib, runpy
root = pathlib.Path(__file__).resolve().parent.parent
sys.argv = ["bundle_implant_probe.py", "--export", str(root / "site" / "data" / "inputs" / "bundle_implants.json")]
runpy.run_path(str(root / "probes" / "bundle_implant_probe.py"), run_name="__main__")
