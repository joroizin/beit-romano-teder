#!/bin/bash
# Build SDHLT (seedee) natively on macOS arm64.
# Patches verified on commit df45198 = v1.3.0.
# Usage: tools/build_sdhlt.sh            -> clones into tools/sdhlt/src, binaries into tools/sdhlt/bin
#        tools/build_sdhlt.sh --clean    -> wipe src+bin first
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$HERE/sdhlt"
SRC="$ROOT/src"
BIN="$ROOT/bin"
COMMIT="df45198"          # pinned: v1.3.0 (2026-08-30)

if [[ "${1:-}" == "--clean" ]]; then rm -rf "$SRC" "$BIN"; fi
mkdir -p "$ROOT" "$BIN"

if [[ ! -d "$SRC/.git" ]]; then
  git clone https://github.com/seedee/SDHLT.git "$SRC"
fi
cd "$SRC"
git fetch --quiet origin || true
git checkout --quiet --force "$COMMIT"
git clean -fdq -e build      # ensure a pristine tree before patching (keeps build dir cache)

# 1) treat Darwin like Linux (POSIX code paths, pthreads)
sed -i '' 's/if (${CMAKE_SYSTEM_NAME} MATCHES "Linux")/if (${CMAKE_SYSTEM_NAME} MATCHES "Linux|Darwin")/' CMakeLists.txt
# 2) macOS has no <malloc.h>
sed -i '' 's|^#include <malloc.h>|#ifdef __APPLE__\n#include <stdlib.h>\n#else\n#include <malloc.h>\n#endif|' src/sdhlt/common/win32fix.h
# 3) finite() -> isfinite()
sed -i '' 's/finite(p\[0\]) \&\& finite(p\[1\]) \&\& finite(p\[2\])/isfinite(p[0]) \&\& isfinite(p[1]) \&\& isfinite(p[2])/' src/sdhlt/common/mathlib.h
# 4) std::string passed to printf-style Log()
sed -i '' 's/szWadFileName, texName, texLumps);/szWadFileName, texName.c_str(), texLumps);/; s/szWadFileName, texName, texBytes);/szWadFileName, texName.c_str(), texBytes);/' src/sdhlt/sdHLCSG/textures.cpp
# 5) HLRAD UB shifts (>=32 bits) miscompiled by clang -O2 on arm64 -> make them safe
python3 - <<'PY'
import re
p = 'src/sdhlt/sdHLRAD/compress.h'
s = open(p).read()
s = s.replace("return (i & ~(~0u << end)) >> start;",
              "return (unsigned int)(((unsigned long long)i & ~(~0ull << end)) >> start);")
s = s.replace("return i & (~(~0u << start) | (~0u << end));",
              "return (unsigned int)((unsigned long long)i & (~(~0ull << start) | (~0ull << end)));")
s = re.sub(r"\(bitget \(\*(p\d), 0, 23\) \| bitput \(1, 23, 24\)\) >> \(1 \+ max - bitget \(\*p\d, 23, 31\)\)",
           lambda m: "safe_shr (bitget (*%s, 0, 23) | bitput (1, 23, 24), 1 + max - bitget (*%s, 23, 31))" % (m.group(1), m.group(1)), s)
s = s.replace("inline unsigned int bitget",
              "inline unsigned int safe_shr (unsigned int x, unsigned int n) { return n >= 32 ? 0u : x >> n; }\n\ninline unsigned int bitget", 1)
open(p, 'w').write(s)
PY
# 6) C++17 for std::clamp; silence 'register' keyword errors
cmake -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_STANDARD=17 -DCMAKE_CXX_FLAGS="-Wno-register"
cmake --build build -j"$(sysctl -n hw.ncpu)"

# Collect binaries + support files
for f in sdHLCSG sdHLBSP sdHLVIS sdHLRAD sdRIPENT; do cp -f "tools/$f" "$BIN/"; done
for f in sdhlt.wad sdhlt.fgd settings.txt wad.cfg lights.rad; do [[ -f "tools/$f" ]] && cp -f "tools/$f" "$BIN/"; done
file "$BIN"/sd*
echo "SDHLT built -> $BIN"
