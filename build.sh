#!/usr/bin/env bash
set -euo pipefail
source env.sh
mkdir -p build
picasso -o build/mesh.shbin mesh.v.pica
python3 - <<'PY'
from pathlib import Path
b=Path('build/mesh.shbin').read_bytes()
assert b[:4]==b'DVLB'
Path('build/mesh.h').write_text('static const unsigned char shaderBlob[] __attribute__((aligned(4))) = {'+','.join(map(str,b))+'};\n')
PY
nds=shared/nds_first_person_test
arch=(-march=armv6k -mtune=mpcore -mfloat-abi=hard -mtp=soft)
for unit in main.c "$nds/source_playable/play_session.c" "$nds/source_items_v15/gameplay_core.c"; do
 arm-none-eabi-gcc -std=gnu11 -O2 -g -Wall -Wextra -Werror -mword-relocations -ffunction-sections -fdata-sections -D__3DS__ -Ibuild -I"$nds/source_playable" -isystem "$CTRULIB/include" "${arch[@]}" -c "$unit" -o "build/$(basename "$unit" .c).o"
done

if [[ ${1:-} == objects ]]; then exit 0; fi
bash engine.sh
bash bundle.sh
