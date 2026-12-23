#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
dest=${1:?Supply a new destination directory}
mkdir -- "$dest"
dest=$(cd "$dest" && pwd)
cd "$root"
# Allowlist keeps build products, virtual environments and model files out.
files=(.github/workflows/{docs,gds,test}.yaml .gitignore LICENSE LICENSE.template
       README.md info.yaml docs/info.md src/{config.json,pe.sv,tt_um_kartar_r1_log8.sv}
       test/{Makefile,requirements.txt,run_icarus.sh,tb.v,test.py}
       host/{protocol.py,rp2040_bridge.py,run_tiny_llm.py,stream.sv,verify_deepseek_slice.py}
       scripts/export_tt_repo.sh)
tar -cf - "${files[@]}" | tar -xf - -C "$dest"
git init -q -b main "$dest"
git -C "$dest" add -- .
git -C "$dest" diff --cached --check
echo "Standalone project staged in $dest"
