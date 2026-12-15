#!/usr/bin/env bash
set -euo pipefail
source env.sh
src=main.c
assets=romfs
includes=(-I. -Ibuild)
if [[ "${1:-}" == focus* ]]; then
  if [[ "${1:-}" == focus-old ]]; then
    old=work/r29-baseline
    src="$old/main.c"
    includes=(-I"$old" -I"$old/build" -I. -Ibuild)
  fi
  sed -e '/^#include "test\/stress.h"/a #include "test/focus.h"' \
      -e 's/stressFrame(\&g,frame);/stressFrame(\&g,frame);focusFrame(\&g,frame);/' "$src" > intermediate/focus.c
  grep -q 'focusFrame(&g,frame);' intermediate/focus.c
  src=intermediate/focus.c
fi
if [[ "${1:-}" == stock-motion* ]]; then includes+=(-DSTOCK_MOTION); fi
if [[ "${1:-}" == stock* ]]; then
  draw=scene_draw.h
  probe=stock_probe.h
  if [[ "$1" == stock-action* ]]; then probe=stock_action_probe.h; fi
  if [[ "$1" == stock-round* ]]; then probe=stock_round_probe.h; fi
  if [[ "$1" == stock-old || "$1" == stock-ref || "$1" == *-before ]]; then
    # The old program indexes its matching stock.bin by compile-time offsets.
    old=work/r33-baseline
    if [[ "$1" != *-before ]]; then old=work/r32-baseline; fi
    if [[ "$1" == stock-round-before ]]; then old=work/r34-baseline; fi
    src="$old/main.c"
    includes=(-I"$old" -I"$old/build" -I. -Ibuild)
    if [[ "$1" == stock-motion-before ]]; then includes+=(-DSTOCK_MOTION); fi
    assets=intermediate/stock_romfs
    mkdir -p "$assets"
    cp -- romfs/* "$assets/"
    cp -- "$old/romfs/stock.bin" "$assets/stock.bin"
    cmp "$old/romfs/performance.bin" "$assets/performance.bin"
  fi
  if [[ "$1" == stock-ref ]]; then
    # Separate high-precision control. Never linked into the SD build.
    sed '/floorScene=C3D_RenderTargetCreateFromTex/s/GPU_RB_DEPTH16/GPU_RB_DEPTH24_STENCIL8/' "$old/scene_draw.h" > intermediate/stock_ref.h
    draw=stock_ref.h
  fi
  sed -e "/^#include \"test\/stress.h\"/a #include \"../test/$probe\"" \
      -e "s|#include \"scene_draw.h\"|#include \"$draw\"|" \
      -e 's/stressFrame(\&g,frame);/stressFrame(\&g,frame);stockFrame(\&g,frame);/' "$src" > intermediate/stock_probe.c
  grep -q 'stockFrame(&g,frame);' intermediate/stock_probe.c
  src=intermediate/stock_probe.c
fi
arch=(-march=armv6k -mtune=mpcore -mfloat-abi=hard -mtp=soft)
arm-none-eabi-gcc -std=gnu11 -O2 -Wall -Wextra -Werror -mword-relocations -ffunction-sections -fdata-sections -D__3DS__ -DSTEREO_TEST "${includes[@]}" -Ishared/nds_first_person_test/source_playable -isystem "$CTRULIB/include" "${arch[@]}" -c "$src" -o intermediate/showcase.o
bash engine.sh showcase
3dsxtool work/showcase_runtime.elf intermediate/stress.3dsx --smdh=build/play.smdh --romfs="$assets"
