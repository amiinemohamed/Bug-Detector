"""Build one repo's snapshots in its own process: python scripts/build_dataset.py <repo> <horizon> <snaps>"""
import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.ml.dataset import build_repo_dataset
repo, h, s = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
t = time.time()
df = build_repo_dataset(f"data/repos/{repo}", n_snapshots=s, horizon_days=h)
Path("data/parts").mkdir(parents=True, exist_ok=True)
df.to_csv(f"data/parts/{repo}_h{h}_s{s}.csv", index=False)
print(repo, h, len(df), f"{time.time()-t:.0f}s")
