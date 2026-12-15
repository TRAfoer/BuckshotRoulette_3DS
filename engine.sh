#!/usr/bin/env bash
# Rebuild just the platform glue against the camera lab's immutable template.
set -euo pipefail
cd "$(dirname "$0")"
LAB="$PWD"
mkdir -p work/ram
if [[ ${1:-} != inner ]]; then
    exec unshare -Urm bash engine.sh inner "$@"
fi
shift
source ./env.sh
CACHE="$CTR_SDK_ROOT/godot"
case "${1:-}" in
    '') main="$LAB/build/main.o"; elf=engine; stripped=runtime ;;
    showcase) main="$LAB/intermediate/showcase.o"; elf=showcase; stripped=showcase_runtime ;;
    *) echo "usage: bash engine.sh [showcase]" >&2; exit 2 ;;
esac
for obj in "$main" build/play_session.o build/gameplay_core.o; do test -s "$obj"; done

mount -t tmpfs -o size=3200M tmpfs work/ram
R="$LAB/work/ram"
export TMPDIR="$R/tmp" PYTHONDONTWRITEBYTECODE=1 HOME="$R/home"
mkdir -p "$TMPDIR" "$HOME" "$R/godot"
# The platform build is shared by the public and showcase links. Only these
# inputs affect it. The game object files are always linked from this build.
suffix=.3ds.template_release.arm32.nothreads
inputs=(engine.sh env.sh "$CTR_SDK_ROOT/env.sh" port.py bridge/engine.inc bridge/camera.h support/godot/port.py)
key=$({ sha256sum "${inputs[@]}"; stat -c '%n %s %y' "$CACHE"/{objects.tar,sdk.tar,scons.tar,godot.tar.gz}; } | sha256sum | cut -d' ' -f1)
kit="$LAB/work/engine-$key.tar"
objects=("platform/3ds/godot_3ds$suffix.o" "platform/3ds/os_3ds$suffix.o")
link=(platform/3ds/filesystem/{dir_access_3ds,file_access_3ds}"$suffix.o"
      main/libmain modules/libmodules modules/libmodule_gdscript modules/libmodule_text_server_fb
      platform/libplatform drivers/libdrivers scene/libscene servers/libservers core/libcore)
for ((i=2; i<${#link[@]}; i++)); do link[i]+="$suffix.a"; done

if [[ -s $kit ]]; then
    echo "Using cached Godot platform objects"
    cd "$R/godot"
    tar xf "$kit"
else
    export DEVKITPRO="$R/sdk"
    export DEVKITARM="$DEVKITPRO/devkitARM" CTRULIB="$DEVKITPRO/libctru"
    export PORTLIBS_ROOT="$DEVKITPRO/portlibs" PORTLIBS="$DEVKITPRO/portlibs/3ds"
    mkdir -p "$DEVKITPRO"
    export PATH="$DEVKITPRO/tools/bin:$DEVKITPRO/devkitARM/bin:$PATH"
    tar xf "$CACHE/sdk.tar" -C "$DEVKITPRO"
    chmod +x "$DEVKITPRO"/devkitARM/arm-none-eabi/bin/*
    chmod +x "$DEVKITPRO"/devkitARM/bin/* "$DEVKITPRO"/devkitARM/libexec/gcc/arm-none-eabi/*/{cc1,cc1plus,collect2,lto*} "$DEVKITPRO"/tools/bin/*
    tar xf "$CACHE/scons.tar" -C "$R"
    export PYTHONPATH="$R/scons"
    cd "$R/godot"
    tar xzf "$CACHE/godot.tar.gz" --strip-components=1
    tar xf "$CACHE/objects.tar"
    cp "$LAB"/bridge/{camera.h,engine.inc} platform/3ds/
    python3 -B "$LAB/port.py"
    python3 -B -m SCons -j3 platform=3ds target=template_release devkitpro="$DEVKITPRO" \
        scu_build=yes scu_limit=5 threads=no deprecated=no optimize=size warnings=no \
        module_gdscript_enabled=yes modules_enabled_by_default=no module_text_server_fb_enabled=yes \
        module_freetype_enabled=no module_regex_enabled=no disable_advanced_gui=yes \
        use_static_cpp=yes debug_symbols=no progress=no "${objects[@]}"
    tar cf "$kit.$elf.tmp" "${objects[@]}" "${link[@]}"
    mv "$kit.$elf.tmp" "$kit"
fi
# Same order and ABI as the 3DS template link. No probe objects or startup
# main from the handheld build are allowed into this executable.
arm-none-eabi-g++ -o "$elf.elf" -specs=3dsx.specs -march=armv6k -mtp=soft -mfpu=vfp -mfloat-abi=hard -Os \
    "${objects[@]}" "$main" "$LAB/build/play_session.o" "$LAB/build/gameplay_core.o" \
    "${link[@]}" -L"$DEVKITPRO/portlibs/armv6k/lib" -L"$DEVKITPRO/portlibs/3ds/lib" \
    -L"$DEVKITPRO/libctru/lib" -lcitro3d -lctru -lfreetype -lbz2 -lpng -lz
arm-none-eabi-size "$elf.elf"
arm-none-eabi-strip -s -R .comment -R .gnu.version --strip-unneeded "$elf.elf" -o "$stripped.elf"
cp "$elf.elf" "$stripped.elf" "$LAB/work/"
