"""Convert source-post RGB levels to the PICA scene path, before its 7-step grade."""
from pathlib import Path
from functools import cache
import json

levels = [round(i*255/7) for i in range(8)]


@cache
def display_rgb(name):
    samples = json.loads((Path(__file__).parent/'build/surface_colors.json').read_bytes())['samples']
    return tuple(samples[name]['rgb'])


def vertex_rgb(name):
    # White texture, 2x modulation. Aim for the centre of each output bin
    # with enough margin for the fixed-point multiply and raster interpolation.
    def tint(c):
        step = levels.index(c)
        if step==0:
            return 0
        if step==7:
            return 128
        return round((step+.5)*255/14)
    v = tuple(tint(c) for c in display_rgb(name))
    assert tuple(levels[min(7,2*c*7//255)] for c in v)==display_rgb(name)
    return v
