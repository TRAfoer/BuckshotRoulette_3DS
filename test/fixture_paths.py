"""Read the original input records without modifying the generated metadata."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workspace_paths import WORKSPACE, workspace_path


# Some checksums refer to a specific older capture. Use its frozen input
# even when the current 3DS project has a file with the same name.
CAPTURES = {
    'pica200_walk_2026-12-12': 'support/walk',
    'pica200_tempo_2026-12-14': 'test/fixtures/r20',
    'pica200_stereo_2026-12-14': 'test/fixtures/r21',
    'pica200_balance_2026-12-14': 'test/fixtures/r22',
}


def input_file(project, name):
    file = workspace_path(name)
    parts = file.relative_to(WORKSPACE).parts
    if parts and parts[0] in CAPTURES:
        return project.joinpath(CAPTURES[parts[0]], *parts[1:])
    return file
