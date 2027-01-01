---
name: solidcam-tool-library
description: "Work with the SolidCAM tool library `ToolsAssemblies_v2.tls` for the VMC500 (Sinumerik 828D, BT40): read it, add tools into holders, choose a holder and stick-out, compute stick-out from the machine length offset, cross-check the machine tool table against the library and flag wrong holders or offsets, set cutting data, sync to the repo. Use whenever an agent touches `.tls`/`.tlp` tool data, tool holders, tool lengths or offsets, or syncs tools between the machine and SolidCAM."
---

# SolidCAM Tool Library and Holders

## Files

- Source of truth: `I:\Solid\tools\ToolsAssemblies_v2.tls`. It is the only library. The old `ToolsAssemblies.tls` was deleted; do not restore it.
- Repo copy: `siemens_sinumerik_828d\noname_vmc500_4x\tools\ToolsAssemblies_v2.tls`. Copy the `I:` file byte for byte.
- The Vericut `vericut\ToolsAssemblies.tls` is separate Vericut data. Leave it alone unless asked.
- A part's own tool table is `<part dir>\ToolTable.tlp`, same XML format. You can take cutters from it (see "Add a tool").
- MachSim machine: `mashsim\vmc500_4x\vmc500_4x.xml`, with `holder_transform` identity.

Scripts are in `scripts/`. Run them with `python -I`. They only read the library, unless you pass `--write`.

| Script | What it does |
|---|---|
| `tls_report.py LIB [--tool N] [--holders]` | Lists every tool: holder chain, cutter, TL, mount, stick-out, VZ, nose. `--holders` groups by holder and shows the nose values. |
| `tls_add_tool.py LIB --template T --number N --stick S [--cutter-from FILE:T] [--desc TEXT] [--replace] [--write]` | Copies a template tool with its holder chain, gives it new unique IDs and ExtrId, sets T, OffsetNum, mount and VZ. Optionally swaps in a cutter from another library or `.tlp`. `--replace` puts the result in place of existing tool N: to move a cutter to another holder, give `--cutter-from <backup of LIB>:N`. |
| `machine_tool_table.py --host HOST --out FILE.csv [--json FILE]` | Reads the tool table of the machine over the network, read only, into the CSV that `tls_machine_check.py` takes. |
| `tls_machine_check.py LIB MACHINE.csv [--k 8.3] [--tol 1] [--all] [--skip T,T]` | Compares machine length offsets of loaded tools with the library and reports OK, a wrong stick-out, or an impossible holder (with candidate holders). |

## File format

- The `.tls` is XML in latin-1 with CRLF line endings. The first line is the comment `<!--xml ...-->`. Some `Description` attributes contain line breaks, so the file has exactly 8 CRLF in total. Check that this count is unchanged after every edit.
- Structure: `Tool` (Type=0, `ToolNumber`, `ToolName`) → holder components (Type=2; ShapeType 1 = sketch, 2 = STL) → cutter (Type=1, ShapeType 0).
- Each component has:
  - `Mounting/MountingPos z` (where it sits in its parent's joint);
  - `Shape/Profile` (`Line`/`Arc`, x = radius, y = axial);
  - `Joints/Joint/PlugIn/PlugInPos z` (where its child sits).
- The cutter's `CutPoints/CutPoint` carries `OffsetNum` (= T number) and `VZ` (= −distance from the spindle ear tips to the tool tip).
- Cutter `LenParams`: D, CL (cutting length), SL (shoulder), SD (neck), AD (shank), TL (overall). `ToolType`: 0 drill, 2 end mill, 7 slot mill, 20 face mill.
- Every `CompTool` `ID` must be unique across the file.
- Edit by **text replacement** of the exact old string (assert it occurs once), never by re-serializing with ElementTree: SolidCAM's text does not survive a round trip.
- Do not use `sed -i` on the library: in Git Bash it turns CRLF into LF. Use Python with `newline=''`.
- Parse the result with ElementTree only as a check.
- Back up before writing (scratchpad, `*.before_<what>.tls`). Never keep backups in the repo.

## Spindle and holder geometry (measured on the machine)

- The BT40 drive keys ("ears") stick out 8.3 mm below the spindle face. The gap from that face to the top of the holder flange is 2.8 mm.
- Measured from the ear tips to the bottom of the flange: **19 mm**.
- In MachSim, spindle z=0 is the ear tips, and the assembly's VZ=0 sits there.
- Sketch BT40 component: flange bottom `y0=-64.4`, 25 mm flange, `MountingPos z=9`, joint −28 (or the DC-specific value).
- Haas STL holders (`BT40-ER25/ER32-70-1`): top `MountingPos z=8`.
- Do not change these values. New tools must copy them, which is what happens when you copy a template.
- The BT40 gauge line is 2 mm above the flange top, which is about 8 mm above the ear tips.
- **nose** = the distance from the ear tips to the face the cutter sits against. It equals **the holder's nominal gauge length − 8**.
- **stick** (stick-out) = cutter TL − cutter `MountingPos z` = how far the cutter tip is beyond the holder face.
- **|VZ| = nose + stick.**
- Safe side: a simulated spindle that is closer to the part than the real one is safe. The reverse is dangerous: a tool drawn longer than it really is hides collisions of the spindle or holder.

### Holders in the library (templates T988–T999 have S1 F1 on purpose)

| Holder (component chain) | Gauge L | nose | Template | Notes |
|---|---|---|---|---|
| BT40 > BT40 ER 16x70 (sketch) | 70 | 62 | T999 | ER16 collet, shank up to 10 |
| BT40 > BT40 ER 16x100 | 100 | 92 | T996 | |
| BT40 > BT40 ER16 3.5in Lyndex B4007-0016-3.50 | 88.9 | 80.9 | T987 | Lyndex-Nikken, nose Ø32 (1.26 in); T7 sits in it |
| BT40-ER25-70-1 > ER25UM-1 (Haas STL) | 70 | 62.5 | T998 | ER25, shank up to 16 |
| BT40-ER32-70-1 > ER32UM-1 (Haas STL) | 70 | 62.5 | T997 | ER32, shank up to 20 |
| BT40 > BT40 ER 25x100 | 100 | 92 | T988 | simple sketch, Ø42 (ER25 nut) |
| BT40 > BT40 ER25 2.25in Lyndex B4007-0025-2.25 | 57.15 | 49.15 | T986 | Lyndex-Nikken, nose Ø42 (1.65 in); T877/T878 |
| BT40 > BT40 ER25 4in Lyndex B4017-0025-4.00 | 101.6 | 93.6 | T985 | Lyndex-Nikken Pro, drawn as Ø42 cylinder; T876 |
| BT40 > BT40 ER 32x100 | 100 | 92 | T993 | |
| BT40 > BT40-ER25-36 | 36 | 28 | T989 | short Haas 04-0968 |
| BT40 > BT40-ER32-36 | 36 | 28 | T990 | short Haas 04-0969 |
| BT40 > BT40-ER25-36 > C16-B10 > B10 chuck 0.6-6 key | (131 total) | 80 | T446 | drill chuck B10, arbor sunk in, ~2 mm visible |
| BT40 > BT40-ER32-36 > C20-B18 > B18 chuck 3-16 key | (131 total) | 123 | T445 | drill chuck B18 |
| BT40 > BT40-APU13-110L | 110 | 102 | T444 | integral drill chuck 1–13 |
| BT40 > DC4-90 | 90 | 82.8 | T994 | catalog about 63 below the flange |
| BT40 > DC6-120 | 120 | 114.36 | T995 | +2.4 mm is the collet sticking out, intentional |
| BT40 > BT40 1.25 weldon | 70 | 62 | T992 | fixed seat, inch cutters |
| BT40 > BT40 fbm16 60l / fbm22 45l / fbm27 45l | 60 / 45 / 45 | 62 drawn | T3 / T21 / T580 | **Open question:** all three are drawn 43 below the flange regardless of L. The user must measure before anyone trusts or changes them. |

Regenerate the nose list with `tls_report.py LIB --holders`. If a new holder does not fit `nose = L − 8`, report it; do not silently "fix" it.

Holder components are separate, reusable pieces (holder, then arbor, then chuck), like T445/T446. Never merge them into one invented sketch. When building a new holder, follow the catalog drawing (Haas publishes drawings and STEP files). Keep sketches: the user does not want STEP converted to STL.

## Read the tool table from the machine

```
python -I scripts/machine_tool_table.py --host HOST --out <scratchpad>/tools.csv --json <scratchpad>/tools.json
python -I scripts/tls_machine_check.py "I:\Solid\tools\ToolsAssemblies_v2.tls" <scratchpad>/tools.csv
```

Rules:

- **The machine is strictly read only.** The script can only send reads and checks every packet before it goes out. Do not remove that check, and never add writing of offsets, even though the control may accept it.
- Ask the user for the address and whether the machine is on and may be read now. Do not scan the network for it.
- **This repository is public.** Never write the address, a password or a tool table read from the machine into the repo, the skill or a commit message. Pass the address with `--host` or the `SINUMERIK_HOST` variable, and write the output outside the repo.
- The read takes a few seconds and was also done with the control idle. `INCOMPLETE` or an error means: do not use the file, run it again.

How it works: S7 protocol, TCP port 102, rack 0, slot 3 (the NCK of this 828D), standard library only. The port must be open in the control's firewall. Addresses (area T, TO unit 1):

| Data | Module | Column | Line |
|---|---|---|---|
| number of tools | TV `0x26` | 1 | 1 |
| T, name, duplo, number of edges, magazine, place | TV `0x26` | 3, 4, 5, 6, 7, 8 | running number 1..n |
| edge data `$TC_DPx` | TO `0x14` | T number | (D − 1) × params per edge + x |
| home place | TD `0x21` | 17 | T number |
| params per edge (35 here) | N area, Y `0x10` | 11 | 1 |

More addresses are in `common.nsp` of a SinuTrain / SINUMERIK Operate installation (`hmi\siemens\sinumerik\hmi\cfg`): module in hex, column in decimal.

Columns of the CSV:

- `T`, `L` (`$TC_DP3`), `R` (`$TC_DP6`): what the check needs. Lengths in mm. `L` and `R` are without wear; `L_wear` and `R_wear` are separate (all 0 on 2027-01-01).
- `name`: the tool name on the machine. It was equal to T for all 50 tools. If it ever differs, match by name and tell the user: T is the control's internal number.
- `loaded`: where the tool is right now. Use this column, not the raw numbers:
  - `magazine`: in the tool changer, at `place`.
  - `spindle`: in the spindle. It counts as loaded; `home_place` is the pocket it came from, which looks empty meanwhile.
  - `buffer` / `loading`: on its way (changer arm, loading point). Read the table again when the machine is still.
  - `no`: only a record in the tool list, the tool is not in the machine. Most are like this (34 of 50 on 2027-01-01). Their length is from the last time they were measured.
- `magazine`, `place`: the control's raw numbers behind `loaded`. 1 = the changer with 16 pockets, 9998 = buffer (place 1 = spindle), 9999 = loading point, 0 = nowhere. `home_place`: the tool's own pocket.
- `type`: Siemens tool type, for example 120 end mill, 140 face mill, 200 drill, 220 centre drill, 710 probe (T1). Skip the probe in the comparison.
- `angle` (`$TC_DP24`): the tip angle for drills and spot drills. `teeth`: `$TC_DP34`.
- Only edge D1 is written. `--all-edges` adds the others, but the check expects one row per T.

The radius on the machine is measured (7.965 for a D16 cutter), so a small difference from the library is normal. Never copy it into the library as the nominal size.

## Machine tool table → library

Read the table from the machine (see "Read the tool table from the machine"), or take a CSV from the user.

**Ground truth rule (user, 2027-01-01):** every tool loaded in the magazine or the spindle (`loaded` = `magazine` or `spindle`) is ground truth: its length and radius on the machine are right, and the library must follow them. Tools that are only listed in the table but not loaded (`loaded` = `no`) are **not synced at all**, unless the user names them. `tls_machine_check.py` skips them by default. `--all` includes them, for a user request only. `--skip T,T` leaves out tools the user says are temporarily in another holder: do not change those in the library. Give `tls_machine_check.py` a CSV with header `T,L,R` (`;` also works): T number, length offset L1 of edge D1 in mm, radius R.

The check rests on **L_machine = |VZ| + K**. The machine measures tool length from the **spindle nose face** (user, 2027-01-01; that face is within about 1 mm of the BT40 gauge line). The face is 8.3 above the ear tips, so **K = 8.3**, which is the script default.

With this K the rule is short: **stick ≈ L_machine − holder gauge length** (exactly L − gauge − 0.3). Example: ER32-36 with an assembly of 90 gives stick about 54.

Tolerance is 1 mm by default, because the gauge line, the spindle face and the measured 19 mm agree only to about ±1 mm. A larger difference is real.

What the script reports and what to do:

- **OK**: |delta| ≤ tol. Nothing to do.
- **STICK-OUT**: the holder fits and only the stick-out differs. The script prints the new mount and VZ.
  - If the library stick-out is only a few mm (up to about 7) **shorter** than the machine's, leave it (user, 2027-01-01). The simulated spindle is then closer to the part than the real one, which is the safe side.
  - If the library is **longer** than the machine, or the difference is large, first make sure the holder is right: ask the user for the approximate stick-out, then pick the holder that gives it. Show the change and apply it after the user agrees.
- **IMPOSSIBLE in this holder**: the stick-out would be negative or longer than the cutter minus a minimum grip (max(10, D)). Either the library holder is wrong or the offset is. Tell the user plainly, for example: "T7 is in ER32-36 in the library, but the offset says the whole assembly is 90: either the stick-out is 54 or there's an error somewhere."
  - The script lists holders whose nose fits. Filter them yourself by collet range against the shank AD, and do not guess: ask.
  - The cutter TL in the library is often not the real length (template default 80). If the user confirms the stick-out (T102: 60–70 in ER32-70, library TL 80), keep the holder and the cutter shape, and only set mount = TL − stick and VZ. The short grip in the library does not matter: the shank inside the holder is not simulated.
- **MISMATCH fixed seat** (fbm, weldon): the stick-out cannot change. Either the holder drawing or the offset is wrong. Report it.
- **NOT IN LIBRARY**: offer to add the tool. The user must say which cutter and which holder.
- **Several tools share one T number**: this can be intentional. T102 is BAP 300R 20 or EXN03R (LNMU), whichever the user has put in (user, 2027-01-01). The script compares with the closest one and names it. Do not delete or renumber such tools.
- **Radius mismatch**: may be a wear offset, or an inch tool (weldon tools have D in inches). Report it; do not change it.

Never change the library automatically from the machine table. Show the list of proposed changes, let the user confirm, then apply them.

## Choosing a holder from a short request

The user talks in shorthand, for example "т7 ер16" or "876 в er16 70 вылет 19". Map it this way:

- `ер16`/`er16` with no length → ER 16x70 (T999). `er16 100` → T996. `er16 3.5in` / Lyndex → T987.
- `er25` / `er32` with no length → the Haas STL 70 holders (T998 / T997). `er25 36` / `er32 36` → T989 / T990. `er25 100` → T988, `er32 100` → T993. Lyndex `er25 2.25in` → T986, `er25 4in` → T985.
- A holder of unknown length ("some ER25"): compute the stick-out for each length from the machine offset and keep only the lengths that leave a sane stick-out and grip. If two remain, ask; the longer holder is the safer one in simulation.
- `b10` / `b18` / drill chuck → T446 / T445. `апу` / `apu` → T444. `dc4` / `dc6` → T994 / T995.
- Stick-out: if it is given, use it. Otherwise compute it from the machine offset: stick = L − K − nose.
- If it still cannot be determined, ask one short question.
- Check that the shank fits the collet (ER16 up to 10, ER25 up to 16, ER32 up to 20).
- Check that stick ≤ TL − grip. If it does not fit, say so.

## Add a tool

1. Look up the cutter. If it comes from a part's `ToolTable.tlp`, use `--cutter-from "<dir>\ToolTable.tlp:<T>"`. This keeps its geometry and cutting data.
2. Dry run: `python -I scripts/tls_add_tool.py "I:\Solid\tools\ToolsAssemblies_v2.tls" --template 999 --number 876 --stick 19 --cutter-from "...ToolTable.tlp:876" --desc "hss slot 10x1.5 er16 70"`.
3. Check nose, mount and VZ, then back up and run it again with `--write`.
4. Set the cutting data (below) by text replacement inside that tool's block only.
5. Fill `Description` as `<material/type> <size> <holder>`, for example `hss slot 10x1.5 er16 70`, `b18 er32 36`, `apu13 110`. The cutter material (hss, carbide) goes into the name.
6. Run `tls_report.py --tool N`. Check the XML parses, the IDs are unique and the CRLF count is 8.
7. Have the user reload the library and look at the tool in SolidCAM. **Do not commit before the user says it is right.** Change one tool at a time.

Drills: M42 HSS-Co, 135° point (`A=135`), HelicalAngle 30.

Do not switch a cutter between Parameter Data and Sketch (ShapeType 0/1). Keep CL, the head height in the sketch, and R/TD consistent. A tip radius must be a real `Arc`.

## Cutting data

The user wants cautious values.
- Default material: low-carbon steel (1010).
- Machine: a Chinese VMC of 1.5–2 t with medium rigidity. Spindle limit 8000–8500 rpm, even though the machine allows 9990.
- Cutters are cheap Chinese ones; inserts too, including the ISCAR HELI2000 body (T537).
- EXN/LNMU high-feed clones: 0.2 mm/tooth (EXN02), 0.3 (EXN03). Never the catalog maximum.
- HSS in steel: Vc about 20 m/min. Cheap carbide: about 40 m/min.
- Thin or fragile cutters (1–3 mm, T-slot, thread mills T12/T936, T2, large HSS T520/T525): fz about 0.01.
- In `Feeds`, `LeadIn` and `LeadOut` are **percent of the feed**, not mm/min (SolidCAM default 100). `Normal`, `Finish`, `Z` and `Link` are mm/min; `Spins` `Rate` and `Finish` are rpm. Each value is set twice: once in the Default condition set and once in the material set.
- Templates T988–T999 stay at S1 F1 so that copied data is noticed.
- Ask the material (HSS or carbide) if it is unclear.

Current examples: T444/T445 (8 mm drill) 900 rpm / F100, T446 (5 mm drill) 1400 / F100, T876 (HSS T-slot 10x1.5) 650 / F40, T877 (carbide T-slot 9.7, 3 teeth) 2000 / F150, finish F110 (user's choice); T878 (11.7) 1650 / F125, finish F90 (same Vc and chip load as T877).

## Sync and commit

1. Copy `I:\Solid\tools\ToolsAssemblies_v2.tls` to the repo path and check with `cmp` that they are identical.
2. Stage only that file and commit as `Sergei Iudin <tsipa740@gmail.com>`. Never use `--no-verify`.
3. Push when the user asks: "коммить и пушь" means both.
