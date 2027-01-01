"""Report tools and holders of a SolidCAM .tls/.tlp tool library.

usage: python -I tls_report.py LIBRARY [--holders] [--tool N]

Per tool: holder chain, cutter, TL, MountingPos, stick-out (TL - mount of the
cutter in its parent), VZ (ear tips -> tip), and the implied "nose depth"
|VZ| - stick = distance from the spindle ear tips (MachSim z=0) to the face the
cutter is mounted against.
"""
import re, sys, xml.etree.ElementTree as ET
from collections import defaultdict

def load(p):
    t = open(p, encoding='latin-1').read()
    return ET.fromstring(re.sub(r'^<!--xml.*?-->', '', t).strip())

def f(x):
    try: return float(x)
    except (TypeError, ValueError): return None

def tools(root):
    for tool in root.find('Components').findall('CompTool'):
        chain, cutter = [], None
        def walk(c):
            nonlocal cutter
            cs = c.find('Components')
            for k in (cs.findall('CompTool') if cs is not None else []):
                if k.get('Type') == '1':
                    cutter = (k, c)
                else:
                    chain.append(k); walk(k)
        walk(tool)
        yield tool, chain, cutter

def info(tool, chain, cutter):
    d = dict(T=tool.get('ToolNumber'), name=tool.get('ToolName') or '',
             chain=[c.get('Name') for c in chain], shapes=[c.get('ShapeType') for c in chain])
    if cutter:
        k, parent = cutter
        lp = {e.tag: e.get('Val') for e in (k.find('Shape/LenParams') or [])}
        mp = k.find('Mounting/MountingPos')
        cp = k.find('CutPoints/CutPoint')
        d.update(cutter=k.get('Name'), desc=k.get('Description') or '', tt=k.get('ToolType'),
                 D=lp.get('D'), TL=f(lp.get('TL')), mount=f(mp.get('z')) if mp is not None else 0.0,
                 VZ=f(cp.get('VZ')) if cp is not None else None,
                 parent=parent.get('Name'))
        if d['TL'] is not None:
            d['stick'] = d['TL'] - (d['mount'] or 0.0)
            if d['VZ'] is not None:
                d['nose'] = round(-d['VZ'] - d['stick'], 2)
    return d

def main():
    a = sys.argv[1:]
    root = load(a[0])
    rows = [info(*x) for x in tools(root)]
    if '--tool' in a:
        n = a[a.index('--tool') + 1]; rows = [r for r in rows if r['T'] == n]
    if '--holders' in a:
        g = defaultdict(list)
        for r in rows:
            if r.get('nose') is not None and r['T'] not in ('0', None):
                g[' > '.join(r['chain'])].append((r['T'], r['nose']))
        for k, v in sorted(g.items()):
            noses = sorted({n for _, n in v})
            print(f"{k:60s} nose={noses} tools={[t for t, _ in v]}")
        return
    for r in rows:
        print(f"T{r['T']:>4} {' > '.join(r['chain']):55s} | {r.get('cutter','-')} [{r.get('desc','')}] "
              f"D={r.get('D')} TL={r.get('TL')} mount={r.get('mount')} stick={r.get('stick')} "
              f"VZ={r.get('VZ')} nose={r.get('nose')}")

if __name__ == "__main__":
    main()
