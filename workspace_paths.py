"""Resolve local build inputs, including the paths saved by older exports."""
import json
import os
from pathlib import Path

PROJECT = Path(__file__).resolve().parent
WORKSPACE = PROJECT.parent
NDS = WORKSPACE / 'NDS'
N = NDS / 'nds_first_person_test'
ORIGINAL = WORKSPACE / 'Original'
RAW = ORIGINAL / 'buckshot_pck_raw'

# Shared tools are installed outside the project. Resolve before tests change cwd.
SDK_ROOT = Path(os.environ.get(
    'CTR_SDK_ROOT', 'C:/devkitPro/3ds' if os.name == 'nt' else '/mnt/c/devkitPro/3ds'
)).resolve()
CIA_TOOLS = SDK_ROOT / 'cia-tools'

# The visual reference passes use 4.7. The camera PCK and source samplers
# still use the 4.1.1 binary in NDS/vendor.
def reference_godot():
    name = 'Godot_v4.7-stable_mono_win64_console.exe'
    bundled = NDS / 'vendor/godot4.7' / name
    fallback = WORKSPACE.parent / 'Godot_v4.7-stable_mono_win64' / name
    program = Path(os.environ.get('BUCKSHOT_GODOT_47', bundled if bundled.is_file() else fallback))
    if os.name == 'nt' and program.resolve().drive.upper() != 'C:':
        raise ValueError('Godot must be installed on C:')
    return program


def workspace_path(name):
    """Interpret a current workspace key or a path recorded before the split."""
    value = str(name).replace('\\', '/')
    if '/Current/' in value:
        value = value.split('/Current/', 1)[1]
    elif value.startswith('Current/'):
        value = value[len('Current/'):]
    if value.startswith('experiments/'):
        value = value[len('experiments/'):]
    first, _, tail = value.partition('/')
    if first in ('pica200_motion_2026-12-14', 'pica200_recovery_2026-12-14'):
        return PROJECT / tail
    if first == 'scene_3ds_2026-12-12':
        return PROJECT / 'support/scene' / tail
    if first in ('buckshot_pck_raw', 'main.scn'):
        return ORIGINAL / value
    if first.startswith('nds_') or first in ('.work', 'vendor'):
        return NDS / value
    return WORKSPACE / value


def scene_config(file):
    """Rebase inherited absolute paths in memory before starting Godot."""
    def rebase(value):
        if isinstance(value, dict):
            return {k: rebase(v) for k, v in value.items()}
        if isinstance(value, list):
            return [rebase(v) for v in value]
        if isinstance(value, str) and '/Current/' in value.replace('\\', '/'):
            return workspace_path(value).as_posix()
        return value

    return rebase(json.loads(file.read_bytes()))
