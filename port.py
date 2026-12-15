"""Patch the private Godot extraction only. Keep the cached probe ABI."""
from pathlib import Path
from runpy import run_path

# This applies the exact compiler and platform settings of the cached libraries.
probe = Path(__file__).resolve().parent / "support/godot"
base = run_path(str(probe / "port.py"))
edit = base["edit"]
platform = Path("platform/3ds")
osfile = platform / "os_3ds.cpp"
entry = platform / "godot_3ds.cpp"
edit(platform / "SCsub", ', env.File("#probe_gpu.o")', '')
edit(osfile, '#include "probe.inc"', '#include "engine.inc"')
# Writing logs through a framebuffer console switches the lower LCD to RGB565.
edit(osfile, '''consoleInit(GFX_BOTTOM, NULL);
    printf("Godot 4 / starting Game.pck\\n");
    gfxFlushBuffers();''', 'consoleDebugInit(debugDevice_SVC);')
edit(entry, "6 * 1024 * 1024;", "18 * 1024 * 1024;")
edit(entry, "sdmc:/3ds/GodotProbe/GodotProbe.3dsx", "sdmc:/3ds/BuckshotRoulette/BuckshotRoulette.3dsx")
edit(entry, 'const char *path[6]', 'const char *path[7]')
edit(entry, '"--audio-driver", "Dummy" };', '"--audio-driver", "Dummy", "--quiet" };')
edit(entry, 'Main::setup(binary, 6,', 'Main::setup(binary, 7,')
edit(entry, 'printf("The error of setup was %i\\n", err);', '''fprintf(stderr, "Game.pck setup failed (%i)\\n", err);
        os.finalize();
        gfxExit();''')
edit(entry, 'if (Main::start() == EXIT_SUCCESS)', '''os.set_exit_code(EXIT_FAILURE);
    if (Main::start() == EXIT_SUCCESS)''')
assert "__stacksize__ = 256 * 1024" in entry.read_text()
