import json, random, shutil
from pathlib import Path

ROOT         = Path("data")
HOLDOUT_DIR  = ROOT.parent / "data_holdout"   # data_holdout/<lang>/<cls>
KEEP_RATIO   = 0.08          # ≈ 8 % מהקבוצות

groups = json.load(open(ROOT/"groups.json", encoding="utf8"))
all_gids = sorted(set(groups.values()))
random.seed(42)
holdout_gids = set(random.sample(all_gids, int(len(all_gids)*KEEP_RATIO)))

for lang in ("english", "hebrew"):
    for cls in ("phish", "legit"):
        src_folder  = ROOT/lang/cls
        dst_folder  = HOLDOUT_DIR/lang/cls
        dst_folder.mkdir(parents=True, exist_ok=True)
        for fp in src_folder.iterdir():
            if groups[fp.stem] in holdout_gids:
                shutil.move(fp, dst_folder/fp.name)   # מעביר לקבוצת hold-out
