#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
test -s work/romfs/Game.pck
cp work/romfs/Game.pck romfs/Game.pck
if [[ ${1:-} == showcase ]]; then
  3dsxtool work/showcase_runtime.elf intermediate/showcase.3dsx --smdh=build/play.smdh --romfs=romfs
else
  smdhtool --create "Buckshot Roulette R35" "Godot Camera + PICA200" "3DS Lab / Unofficial" build/icon.png build/play.smdh
  3dsxtool work/runtime.elf build/BuckshotRoulette.3dsx --smdh=build/play.smdh --romfs=romfs
  3dsxdump build/BuckshotRoulette.3dsx build/check.bin
fi
