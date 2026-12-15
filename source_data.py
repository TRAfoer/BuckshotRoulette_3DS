from pathlib import Path
import json,sys,re
from workspace_paths import PROJECT as P, N, RAW
sys.path.insert(0,str(N/'tools'))
from export_cameras import Bin
def path(name):return next((RAW/'.godot/exported').glob('*/*-'+name+'.scn'))
def scn(name):return Bin(path(name)).parse()

def check_revival_timing(script_path):
    """Verify the two audio cues, the intervening timer and the light cue."""
    source = script_path.read_text(encoding='utf8')
    cues = re.findall(
        r'(\w+)\.play\(\)\s+await\s+get_tree\(\)\.create_timer\(\s*'
        r'([\d.]+)\s*,\s*(\w+)\s*\)\.timeout\s+(\w+)\.play\(\)\s+'
        r'(\w+)\.play\("([^"]+)"\)', source)
    expected = ('speaker_playerDefib', 0.85, 'false', 'speaker_heartbeat',
                'animator_pp', 'revival brightness')
    assert any((a, float(delay), pause, b, actor, anim) == expected
               for a, delay, pause, b, actor, anim in cues), script_path.name

if __name__=='__main__':
 for name in ['menu','main','item_beer can']:
  b=scn(name)
  d=b.nodes()
  print(name,len(d),list(d[0]),list(vars(b)))
  (P/f'intermediate/{name}.json').write_text(json.dumps(d,ensure_ascii=True))
  (P/f'intermediate/{name}.lst').write_text('\n'.join('%04d %s  %s  %s'%(r['index'],r['type'],r['path'],r['props'].get('text','')) for r in d),encoding='utf-8')
