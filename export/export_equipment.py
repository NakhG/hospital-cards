"""Site data for the equipment memo: runs probes/equipment_probe.py with --export (writes site/data/inputs/equipment.json).

    python export/export_equipment.py
"""
import sys, pathlib, runpy
root = pathlib.Path(__file__).resolve().parent.parent
sys.argv = ["equipment_probe.py", "--export", str(root / "site" / "data" / "inputs" / "equipment.json")]
runpy.run_path(str(root / "probes" / "equipment_probe.py"), run_name="__main__")
