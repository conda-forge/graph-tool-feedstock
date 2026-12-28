#!/bin/bash

# TEMPORARY, for testing the wheel: installs the files of the published package
# instead of compiling them

set -ex
curl -fsSLO https://conda.anaconda.org/conda-forge/osx-arm64/graph-tool-base-4.7-py314h8e39fd7_0.conda
"${PYTHON}" - <<'EOF'
import os, tarfile, zipfile
from compression import zstd
with zipfile.ZipFile("graph-tool-base-4.7-py314h8e39fd7_0.conda") as z:
    name, = [n for n in z.namelist() if n.startswith("pkg-")]
    with z.open(name) as f, zstd.open(f) as d, tarfile.open(fileobj=d, mode="r|") as t:
        t.extractall(os.environ["PREFIX"], filter="data")
EOF
