#!/bin/sh
# Downloads both sources into data/ (about 400 MB on disk). Needs git and python3.
set -e
mkdir -p data && cd data
[ -d pollock ] || { git clone -q --depth 1 --filter=blob:none --sparse https://github.com/HPI-Information-Systems/Pollock pollock; (cd pollock && git sparse-checkout set polluted_files); }
[ -d fte ] || git clone -q --depth 1 --filter=blob:none --no-checkout https://github.com/fivethirtyeight/data fte
cd fte
git ls-tree -r --name-only HEAD | grep -i '\.csv$' > ../fte.txt
python3 - <<'P'
import hashlib
folders = {}
for p in (x.strip().strip('"') for x in open("../fte.txt")):
    folders.setdefault(p.split("/")[0], []).append(p)
order = sorted(folders, key=lambda f: hashlib.sha256(("rowmend" + f).encode()).hexdigest())[:60]
open("../fte_pick.txt", "w").write("\n".join(sorted(folders[f])[0] for f in order) + "\n")
P
git sparse-checkout init --no-cone
{ echo /README.md; echo /LICENSE; sed 's/^/\//' ../fte_pick.txt; } | git sparse-checkout set --no-cone --stdin
git checkout -q
