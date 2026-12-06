"""Create a synthetic git repo (N files, M commits) with git fast-import, for the BNF-01 / CT-12 timing test."""
import random, subprocess, sys
dest, n_files, n_commits = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
subprocess.run(["git", "init", "-q", "-b", "main", dest], check=True)
rnd = random.Random(0)
body = lambda i, v: "".join(f"def func_{i}_{k}(x):\n    if x > {v}:\n        return x * {k}\n    return {v}\n\n" for k in range(12))
out, mark, t = [], 0, 1_500_000_000
def commit(msg, files):
    global mark, t
    mark += 1; t += 3600 * 6
    out.append(f"commit refs/heads/main\nmark :{mark}\ncommitter A <a{mark%7}@x.org> {t} +0000\ndata {len(msg)}\n{msg}")
    if mark > 1: out.append(f"from :{mark-1}")
    for p, c in files:
        out.append(f"M 100644 inline {p}\ndata {len(c.encode())}\n{c}")
    out.append("")
paths = [f"pkg{i%25}/mod_{i}.py" for i in range(n_files)]
commit("Initial import", [(p, body(i, 0)) for i, p in enumerate(paths)])
for c in range(1, n_commits):
    i = rnd.randrange(n_files)
    msg = "Fix bug in module" if rnd.random() < 0.25 else "Update module"
    commit(msg, [(paths[i], body(i, c))])
subprocess.run(["git", "-C", dest, "fast-import", "--quiet"], input="\n".join(out).encode(), check=True)
subprocess.run(["git", "-C", dest, "reset", "-q", "--hard"], check=True)
