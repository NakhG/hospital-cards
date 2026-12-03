"""Site data for the implant memo: runs probes/implant_weights_probe.py with EXPORT=1 (writes site/data/implants.json).

    python export/export_implants.py
"""
import os, pathlib, runpy
os.environ.setdefault("MIN_CASES", "1000")
os.environ["EXPORT"] = "1"
runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / "probes" / "implant_weights_probe.py"), run_name="__main__")
