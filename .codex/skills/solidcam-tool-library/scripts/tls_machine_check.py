"""Check a machine tool table against the SolidCAM tool library.

usage: python -I tls_machine_check.py LIBRARY MACHINE.csv [--k 8.3] [--tol 1.0] [--all] [--skip T,T]

Only tools loaded in the magazine or spindle (column `loaded`, or magazine
not 0 in older CSVs) are checked; --all also checks tools that are only listed in the table.
--skip: T numbers to leave out (e.g. tools temporarily in another holder).

MACHINE.csv: header row, columns T,L,R[,name] (comma or semicolon).
  T = tool number, L = length offset L1 from the machine (mm), R = radius
  offset (mm, optional). One row per tool (first cutting edge D1).

Model: |VZ| in the library = distance from the spindle ear tips (MachSim z=0)
to the tool tip; the machine length L = |VZ| + K. The machine measures length from the
spindle nose face, which is 8.3 above the ear tips: K = 8.3.
nose = |VZ| - stick = ear tips -> face of the holder the cutter sits in.
stick from the machine = L - K - nose.
"""
import csv, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tls_report import load, tools, info

FIXED = ('fbm', 'weldon')   # cutter seat is fixed: stick cannot change

def main():
    a = sys.argv[1:]
    opt = lambda k, d: float(a[a.index(k) + 1]) if k in a else d
    K, tol = opt('--k', 8.3), opt('--tol', 1.0)
    lib = {}
    for x in tools(load(a[0])):
        r = info(*x)
        lib.setdefault(r['T'], []).append(r)
    noses = {}
    for rs in lib.values():
        for r in rs:
            if r.get('nose') is not None:
                noses.setdefault(round(r['nose'], 1), set()).add(' > '.join(r['chain']))
    txt = open(a[1], encoding='utf-8-sig').read()
    rows = list(csv.DictReader(txt.splitlines(), delimiter=';' if ';' in txt.splitlines()[0] else ','))
    skip = set(a[a.index('--skip') + 1].split(',')) if '--skip' in a else set()
    for m in rows:
        if m['T'].strip().lstrip('Tt') in skip:
            continue
        where = (m.get('loaded') or '').strip()
        if not where:   # older CSV without the loaded column
            where = 'no' if (m.get('magazine') or '').strip() in ('0', '0.0', '') else 'magazine'
        if where in ('buffer', 'loading'):
            print(f"T{m['T']}: {where}, moving: read the table again when the machine is still"); continue
        if '--all' not in a and where not in ('magazine', 'spindle'):
            continue   # not loaded: not ground truth
        T = m['T'].strip().lstrip('Tt'); R = m.get('R')
        if (m.get('type') or '').strip() in ('710', '710.0'):
            continue   # probe
        if not (m.get('L') or '').strip():
            print(f'T{T}: no length on the machine'); continue
        L = float(m['L'])
        if T not in lib:
            print(f'T{T}: NOT IN LIBRARY (L={L})'); continue
        r = lib[T][0]
        if len(lib[T]) > 1:
            # several cutters share one T (swapped in the same holder): compare with the closest one
            ok = [x for x in lib[T] if x.get('VZ') is not None]
            if ok:
                r = min(ok, key=lambda x: abs(L - (-x['VZ'] + K)))
            print(f"T{T}: {len(lib[T])} tools share this number in the library; closest: [{r.get('desc')}]")
        if r.get('nose') is None:
            print(f'T{T}: no cutter/VZ in library'); continue
        pred = -r['VZ'] + K; d = L - pred
        chain = ' > '.join(r['chain'])
        stick_m = L - K - r['nose']
        head = f"T{T} [{r.get('desc')}] {chain}: L={L} lib={pred:.2f} delta={d:+.2f}"
        if abs(d) <= tol:
            print(head + '  OK')
        elif any(f in chain.lower() for f in FIXED):
            print(head + f'  MISMATCH: fixed seat, the library holder length is wrong or the offset is')
        elif 0 < stick_m <= r['TL'] - max(10.0, float(r['D'] or 0)):
            print(head + f'  STICK-OUT: library {r["stick"]:g}, machine says {stick_m:.2f} -> mount {r["TL"]-stick_m:.2f}, VZ {-(r["nose"]+stick_m):.3f}')
        else:
            cands = []
            for n, names in sorted(noses.items()):
                s = L - K - n
                if 3 <= s <= r['TL'] - max(10.0, float(r['D'] or 0)):
                    cands.append(f'{"/".join(sorted(names))} (stick {s:.1f})')
            print(head + f'  IMPOSSIBLE in this holder (stick would be {stick_m:.1f}, cutter TL {r["TL"]:g}); '
                  + ('holders that fit: ' + '; '.join(cands) if cands else 'no holder fits: check the offset'))
        if R not in (None, ''):
            try:
                if r.get('D') and abs(float(R) - float(r['D']) / 2) > 0.05:
                    print(f'   T{T}: radius machine {R} vs library D/2 {float(r["D"])/2:g}')
            except ValueError:
                pass

main()
