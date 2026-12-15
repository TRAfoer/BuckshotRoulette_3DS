"""Applied to a fresh extraction of SeleDreams' 3ds revision by engine.sh."""
from pathlib import Path

platform = Path('platform/3ds')
def edit(name, old, new):
    p = Path(name)
    data = p.read_text()
    if data.count(old) != 1:
        raise ValueError((name, old, data.count(old)))
    p.write_text(data.replace(old, new))

# devkitARM r68 has std::mutex. Do not shadow it with the fork's 2024 shim.
edit(platform/'detect.py', ",'#platform/3ds/threading'", "")
edit(platform/'detect.py', "'-DRW_LOCK_H',", "")
edit(platform/'detect.py', "'-Wl,-dead_strip'", "'-pipe'")
edit(platform/'detect.py', "'-Wno-implicit-function-declaration',", '')
edit(platform/'detect.py', ",'-Wincompatible-pointer-types'", '')
edit(platform/'platform_config.h', "#define PLATFORM_THREAD_OVERRIDE", "")
edit(platform/'platform_config.h', '#include "mutex"', '#include <mutex>')
# Keep symbols for diagnosing emulator failures and package separately.
edit(platform/'detect.py', "'-Wl,-S', '-Wl,-x',", "")
(platform/'SCsub').write_text('''Import("env")
files = ["godot_3ds.cpp", "os_3ds.cpp", env.File("#probe_gpu.o")]
files += SConscript("filesystem/SCsub")
env.add_program("#bin/godot", files)
''')
edit(platform/'godot_3ds.cpp', 'int __stacksize__ = STACKSIZE * 8;', '''extern "C" {
unsigned int __stacksize__ = 256 * 1024;
unsigned int __ctru_linear_heap_size = 6 * 1024 * 1024;
}''')
edit(platform/'godot_3ds.cpp', 'OS_3DS os;', '''const char *binary = (argc && argv && argv[0]) ? argv[0] : "sdmc:/3ds/GodotProbe/GodotProbe.3dsx";
    OS_3DS os;''')
edit(platform/'godot_3ds.cpp', 'std::filesystem::path(argv[0])', 'std::filesystem::path(binary)')
edit(platform/'godot_3ds.cpp', 'Main::setup(argv[0]', 'Main::setup(binary')
osfile = platform/'os_3ds.cpp'
os_text = osfile.read_text()
osfile.write_text(os_text[:os_text.index('void OS_3DS::run()')] + '#include "probe.inc"\n' + os_text[os_text.index('void OS_3DS::set_main_loop'):])
edit(osfile, 'archiveUnmountAll();', 'archiveUnmountAll();\n    aptUnhook(&apt_hook_cookie);')
edit(platform/'godot_3ds.cpp', 'printf("Exit code : %d\\n", os.get_exit_code());', 'gfxExit();')
# The 3DS target supplies no socket factory. Omit network initialization in this offline build.
core_types = 'core/register_core_types.cpp'
edit(core_types, '\tip = IP::create();', '#ifndef __3DS__\n\tip = IP::create();\n#endif')
ip_reg = '\tEngine::get_singleton()->add_singleton(Engine::Singleton("IP", IP::get_singleton(), "IP"));'
edit(core_types, ip_reg, '#ifndef __3DS__\n' + ip_reg + '\n#endif')
edit(osfile, 'consoleInit(GFX_BOTTOM, NULL);', '''consoleInit(GFX_BOTTOM, NULL);
    printf("Godot 4 / starting Game.pck\\n");
    gfxFlushBuffers();''')
edit('main/main.cpp', 'ERR_PRINT("No renderers available.");', '''// The adapter uses the 3DS platform driver with the dummy rasterizer.
        renderer_hints = "3ds";''')
