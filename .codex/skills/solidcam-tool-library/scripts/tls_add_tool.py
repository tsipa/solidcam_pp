"""Add a tool to a SolidCAM .tls by copying a template tool (its holder chain).

usage: python -I tls_add_tool.py LIBRARY --template T --number N --stick S
                 [--cutter-from FILE:T] [--desc TEXT] [--replace] [--write]

- Copies the template tool block as text (no XML re-serialization, keeps
  latin-1 / CRLF), gives every CompTool a new unique ID, sets ToolNumber,
  ToolName and OffsetNum to N.
- --cutter-from replaces the template's cutter with the cutter of tool T in
  another .tls/.tlp (e.g. a part's ToolTable.tlp); otherwise the template
  cutter is kept (S1 F1 template data: set cutting data afterwards).
- Sets the cutter MountingPos z = TL - stick and VZ = -(nose + stick), where
  nose is the template's |VZ| - (TL - mount) (ear tips -> holder face).
- --replace: tool N exists; put the new block in its place (to move a cutter
  into another holder: --cutter-from LIBRARY:N --replace). Its cutting data
  come with the cutter.
- Without --write it only prints what it would do.
"""
import re, sys, xml.etree.ElementTree as ET

def block(t, num):
    i = t.find('ToolNumber="%s"' % num)
    if i < 0: raise SystemExit('no tool T%s' % num)
    s = t.rfind('<CompTool', 0, i); d = 0
    for m in re.finditer(r'<(/?)CompTool\b[^>]*?(/?)>', t[s:]):
        if m.group(2): continue
        d += -1 if m.group(1) else 1
        if d == 0: return s, s + m.end()

def cutter_span(b):
    m = re.search(r'<CompTool [^>]*\sType="1"', b)
    s = m.start(); d = 0
    for m2 in re.finditer(r'<(/?)CompTool\b[^>]*?(/?)>', b[s:]):
        if m2.group(2): continue
        d += -1 if m2.group(1) else 1
        if d == 0: return s, s + m2.end()

def num(x): return float(re.search(r'-?[\d.]+', x).group(0))

def main():
    a = sys.argv[1:]; P = a[0]
    opt = lambda k, dflt=None: a[a.index(k) + 1] if k in a else dflt
    tpl, N, stick = opt('--template'), opt('--number'), float(opt('--stick'))
    t = open(P, encoding='latin-1', newline='').read()
    exists = 'ToolNumber="%s"' % N in t
    if exists and '--replace' not in a: raise SystemExit('T%s already exists (use --replace)' % N)
    if not exists and '--replace' in a: raise SystemExit('T%s does not exist' % N)
    s, e = block(t, tpl); b = t[s:e]
    c0, c1 = cutter_span(b); cut = b[c0:c1]
    tTL = num(re.search(r'<TL [^>]*Val="[^"]*"', cut).group(0).split('Val=')[1])
    mp = re.search(r'<MountingPos( z="([^"]*)")?/>', cut)
    tmount = float(mp.group(2) or 0)
    tVZ = float(re.search(r' VZ="([^"]*)"', cut).group(1))
    nose = -tVZ - (tTL - tmount)
    if opt('--cutter-from'):
        f, ct = opt('--cutter-from').rsplit(':', 1)
        src = open(f, encoding='latin-1', newline='').read()
        ss, se = block(src, ct); sb = src[ss:se]; k0, k1 = cutter_span(sb)
        cut = sb[k0:k1]
        cut = re.sub(r'<Mounting ConnectToJoint="[^"]*">', '<Mounting ConnectToJoint="Joint 1">', cut, count=1)
        cut = re.sub(r' VX="[^"]*" VY="[^"]*" VZ="[^"]*"', '', cut)
        cut = re.sub(r'(<CutPoint [^>]*?)(/>)', r'\1 VX="0.000" VY="0.000" VZ="0"\2', cut, count=1)
    TL = num(re.search(r'<TL [^>]*Val="[^"]*"', cut).group(0).split('Val=')[1])
    mount = round(TL - stick, 3)
    if mount < 0: raise SystemExit('stick %.3f > TL %.3f: impossible' % (stick, TL))
    vz = -(nose + stick)
    cut = re.sub(r'<MountingPos( z="[^"]*")?/>', '<MountingPos z="%g"/>' % mount, cut, count=1)
    cut = re.sub(r' VZ="[^"]*"', ' VZ="%.3f"' % vz, cut, count=1)
    cut = re.sub(r'OffsetNum="[^"]*"', 'OffsetNum="%s"' % N, cut, count=1)
    cut = re.sub(r'UsedInPart="[^"]*"', 'UsedInPart="0"', cut, count=1)
    if opt('--desc') is not None:
        if ' Description="' in cut.split('>', 1)[0]:
            cut = re.sub(r' Description="[^"]*"', ' Description="%s"' % opt('--desc'), cut, count=1)
        else:
            cut = re.sub(r'(<CompTool [^>]*?Name="[^"]*")', r'\1 Description="%s"' % opt('--desc'), cut, count=1)
    b = b[:c0] + cut + b[c1:]
    nid = max(int(x) for x in re.findall(r'<CompTool [^>]*?\bID="(\d+)"', t)) + 1
    def newid(m):
        global_ids.append(nid + len(global_ids)); return m.group(1) + 'ID="%d"' % global_ids[-1]
    global_ids = []
    b = re.sub(r'(<CompTool [^>]*?\b)ID="\d+"', newid, b)
    b = re.sub(r'ToolNumber="[^"]*"( ToolName="[^"]*")?', 'ToolNumber="%s" ToolName="%s"' % (N, N), b, count=1)
    # the tool's own tag: drop the template's description (it may hold a CRLF) and give it its own ExtrId
    te = b.index('>')
    tag = re.sub(r' Description="[^"]*"', '', b[:te])
    import time
    tag = re.sub(r'ExtrId="\d+"', 'ExtrId="%s%s"' % (time.strftime('%y%m%d'), N), tag, count=1)
    b = tag + b[te:]
    if exists:
        if t.count('ToolNumber="%s"' % N) != 1: raise SystemExit('T%s is duplicated' % N)
        os_, oe = block(t, N)
        old_ids = re.findall(r'<CompTool [^>]*?\bID="(\d+)"', t[os_:oe])
        out = t[:os_] + b + t[oe:]
    else:
        out = t[:e] + b + t[e:]
    r = ET.fromstring(re.sub(r'^<!--xml.*?-->', '', out).strip())
    if out.count('\r\n') != t.count('\r\n'): raise SystemExit('CRLF count changed: %d -> %d' % (t.count('\r\n'), out.count('\r\n')))
    ids = [x.get('ID') for x in r.iter('CompTool')]
    assert len(ids) == len(set(ids)), 'duplicate IDs'
    print('T%s from template T%s: nose %.3f, TL %g, stick %g, mount %g, VZ %.3f, IDs %s'
          % (N, tpl, nose, TL, stick, mount, vz, global_ids))
    if '--write' in a:
        open(P, 'w', encoding='latin-1', newline='').write(out); print('written')

main()
