"""Read the tool table of a Sinumerik 828D / 840D sl over S7 (TCP 102) into a CSV. Read only.

    python -I machine_tool_table.py --host HOST --out tools.csv [--json raw.json]

The host can also come from the SINUMERIK_HOST environment variable. It is never written to the output.
Every packet goes through check_read_only(): nothing but connect, S7 setup and Read Var is sent.
"""
import argparse
import csv
import json
import os
import socket
import struct
import sys

AREA_N, AREA_T = 0x01, 0x81                    # NCK; tool area (TO unit) 1
TYPES = {"word": ("<H", 2), "double": ("<d", 8), "str": (None, 32)}
CATALOGUE = {"T": (3, "word"), "name": (4, "str"), "duplo": (5, "word"), "edges": (6, "word"),
             "magazine": (7, "word"), "place": (8, "word")}   # module TV, line = running number
# $TC_DPx of an edge (module TO, column = T number, line = (D - 1) * params per edge + x)
EDGE = {"type": 1, "L": 3, "R": 6, "corner_R": 7, "L_wear": 12, "R_wear": 15, "angle": 24, "teeth": 34}
FIELDS = ["T", "L", "R", "D", "name", "duplo", "loaded", "magazine", "place", "home_place", "type", "L_wear", "R_wear", "corner_R",
          "angle", "teeth"]


def check_read_only(p):
    ok = len(p) >= 7 and p[0] == 3 and struct.unpack(">H", p[2:4])[0] == len(p)
    if ok and p[5] == 0xE0:
        ok = p[4] == len(p) - 5
    elif ok:
        ok = len(p) >= 19 and p[4:9] == b"\x02\xf0\x80\x32\x01"
        if ok:
            plen, dlen = struct.unpack(">HH", p[13:17])
            par = p[17:]
            ok = dlen == 0 and len(par) == plen and (
                (par[0] == 0xF0 and plen == 8)
                or (par[0] == 0x04 and plen == 2 + 10 * par[1]
                    and all(par[i:i + 3] == b"\x12\x08\x82" for i in range(2, plen, 10))))
    if not ok:
        raise RuntimeError("refused to send a packet that is not a read")


class Nck:
    def __init__(self, host, slot):
        self.ref = 0
        self.sock = socket.create_connection((host, 102), 5)
        self.sock.settimeout(5)
        r = self._exchange(bytes.fromhex("0300001611e00000000100c0010ac1020100c20201") + bytes([slot]))
        if r[5] != 0xD0:
            raise OSError("connection refused (slot?)")
        r = self._job(bytes.fromhex("f0000001000100f0"))
        self.pdu = min(240, struct.unpack(">H", r[-2:])[0])

    def _recv(self, n):
        b = b""
        while len(b) < n:
            d = self.sock.recv(n - len(b))
            if not d:
                raise OSError("connection closed by the control")
            b += d
        return b

    def _exchange(self, p):
        check_read_only(p)
        self.sock.sendall(p)
        h = self._recv(4)
        return h + self._recv(struct.unpack(">H", h[2:])[0] - 4)

    def _job(self, par):
        self.ref += 1
        s7 = b"\x32\x01\0\0" + struct.pack(">HHH", self.ref & 0xFFFF, len(par), 0) + par
        return self._exchange(b"\x03\0" + struct.pack(">H", len(s7) + 7) + b"\x02\xf0\x80" + s7)

    def read(self, items):
        """items: [(area, module, column, line, type)] -> values, None where the control has none."""
        out, i = [], 0
        while i < len(items):
            batch, size = [], 14
            while i < len(items) and len(batch) < 20:
                size += 4 + TYPES[items[i][4]][1]
                if 12 + 10 * (len(batch) + 1) > self.pdu or (batch and size > self.pdu):
                    break
                batch.append(items[i])
                i += 1
            r = self._job(bytes([4, len(batch)]) + b"".join(
                b"\x12\x08\x82" + struct.pack(">BHHBB", a, col, line, mod, 1) for a, mod, col, line, _ in batch))
            if r[17:19] != b"\0\0":
                raise OSError(f"read refused by the control: {r[17:19].hex()}")
            at = 19 + struct.unpack(">H", r[13:15])[0]
            for *_, t in batch:
                code, kind, n = struct.unpack(">BBH", r[at:at + 4])
                if code != 0xFF:
                    out.append(None)
                    at += 4
                    continue
                n = (n + 7) // 8 if kind in (3, 4, 5) else n
                b = r[at + 4:at + 4 + n]
                fmt, want = TYPES[t]
                if t == "str":
                    out.append(b.split(b"\0")[0].decode("latin1"))
                else:
                    v = struct.unpack(fmt, b[:want])[0] if len(b) >= want else None
                    out.append(round(v, 4) if isinstance(v, float) else v)
                at += 4 + n + n % 2
        return out


def loaded(magazine, place):
    """Where the tool is, from the control's magazine number: 9998 is the buffer (place 1 = spindle),
    9999 the loading point, 0 none."""
    if not magazine:
        return "no"
    if magazine == 9998:
        return "spindle" if place == 1 else "buffer"
    return "loading" if magazine == 9999 else "magazine"


def tool_table(nck):
    count, per_edge = nck.read([(AREA_T, 0x26, 1, 1, "word"), (AREA_N, 0x10, 11, 1, "word")])
    if count is None or not per_edge:
        raise OSError("the control does not give its tool table")
    rows = []
    for line in range(1, count + 1):
        tool = dict(zip(CATALOGUE, nck.read([(AREA_T, 0x26, c, line, t) for c, t in CATALOGUE.values()])))
        if not tool["T"]:
            continue
        tool["loaded"] = loaded(tool["magazine"], tool["place"])
        tool["home_place"], = nck.read([(AREA_T, 0x21, 17, tool["T"], "word")])  # TD toolMyPlace
        for d in range(1, (tool["edges"] or 1) + 1):
            edge = nck.read([(AREA_T, 0x14, tool["T"], (d - 1) * per_edge + x, "double") for x in EDGE.values()])
            rows.append({**tool, "D": d, **dict(zip(EDGE, edge))})
    return count, sorted(rows, key=lambda r: (r["T"], r["D"]))


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--host", default=os.environ.get("SINUMERIK_HOST"), help="address of the control; ask the user")
    p.add_argument("--slot", type=int, default=3, help="slot of the NCK (828D here: 3)")
    p.add_argument("--out", required=True, help="CSV, edge D1 of every tool")
    p.add_argument("--all-edges", action="store_true", help="a row for every edge, not only D1")
    p.add_argument("--json", help="also write every edge as JSON")
    a = p.parse_args()
    if not a.host:
        p.error("--host or SINUMERIK_HOST is needed")
    try:
        nck = Nck(a.host, a.slot)
        try:
            count, rows = tool_table(nck)
        finally:
            nck.sock.close()
    except (OSError, struct.error) as e:
        sys.exit(f"error: no tool table: {e}")
    chosen = rows if a.all_edges else [r for r in rows if r["D"] == 1]
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(chosen)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=1, ensure_ascii=False)
    tools = len({r["T"] for r in rows})
    bad = [r["T"] for r in rows if r["L"] is None or r["R"] is None]
    print(f"{tools} of {count} tools, {len(rows)} edges -> {a.out}")
    for where in ("spindle", "magazine", "buffer", "loading", "no"):
        ts = [f"T{r['T']}" for r in rows if r["D"] == 1 and r["loaded"] == where]
        if ts:
            print(f"{where if where != 'no' else 'not loaded'} ({len(ts)}): {' '.join(ts)}")
    if tools != count or bad:
        sys.exit(f"INCOMPLETE: without length or radius: {bad}")


if __name__ == "__main__":
    main()
