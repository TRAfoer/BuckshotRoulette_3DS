#!/usr/bin/env bash
set -euo pipefail
source env.sh
# Use the production mesh shader and core objects. The separate main is never packaged by sd.py.
sed -e '/GameProfile profile=loadProfile/c\ (void)loadProfile;' -e '/profileWriterStart(/c\ (void)profileWriterStart;' -e '/profileWriterUpdate(/c\ (void)profileWriterUpdate;' -e '/profileWriterFinish(/c\ (void)profileWriterFinish;' -e '/^static void run(void)/i #include "test/showcase.h"' -e 's/^  update(\&g,pending,dt,(unsigned)now);/  (void)update;rehearsal(\&g,pending,dt);/' main.c > intermediate/showcase.c
grep -q 'rehearsal(' intermediate/showcase.c
qa=()
if [[ ${1:-} == donor ]]; then qa=(-DDONOR_REEL); fi
if [[ ${1:-} == loss ]]; then qa=(-DLOSS_REEL); fi
if [[ ${1:-} == revival ]]; then qa=(-DREVIVAL_REEL); fi
arch=(-march=armv6k -mtune=mpcore -mfloat-abi=hard -mtp=soft)
arm-none-eabi-gcc -std=gnu11 -O2 -Wall -Wextra -Werror -mword-relocations -ffunction-sections -fdata-sections -D__3DS__ -DCONTACT_QA "${qa[@]}" -I. -Ibuild -Ishared/nds_first_person_test/source_playable -isystem "$CTRULIB/include" "${arch[@]}" -c intermediate/showcase.c -o intermediate/showcase.o
bash engine.sh showcase
if [[ ${1:-} == donor ]]; then
  3dsxtool work/showcase_runtime.elf intermediate/donor.3dsx --smdh=build/play.smdh --romfs=romfs
else
  bash bundle.sh showcase
fi
