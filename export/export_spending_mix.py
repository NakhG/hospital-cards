"""Site data for the spending memo: runs probes/spending_mix_probe.py --write (writes site/data/inputs/spending_mix.json).

    python export/export_spending_mix.py
"""
import sys, pathlib, runpy
root = pathlib.Path(__file__).resolve().parent.parent
sys.argv = ["spending_mix_probe.py", "--write"]
runpy.run_path(str(root / "probes" / "spending_mix_probe.py"), run_name="__main__")
