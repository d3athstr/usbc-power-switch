#!/bin/bash
# Build the JLCPCB package for the USB-C inline switch (rev A).
#
#   ./make_fab.sh   -> out/fab/usbc-switch-revA-gerbers.zip  (PCB)
#                      out/fab/usbc-switch-revA-bom.csv      (PCBA: J1, J2)
#                      out/fab/usbc-switch-revA-cpl.csv
#
# PCBA is TOP SIDE ONLY (Economic): J1 plug C168690 + J2 socket C165948.
# Everything else is hand-soldered and excluded here. CHECK J1/J2 ROTATION in
# JLC's placement preview before paying - KiCad and JLC disagree on the zero
# orientation of some connector footprints.
set -euo pipefail
cd "$(dirname "$0")"
SRC=usbc-switch-routed.kicad_pcb
FAB=out/fab
BOARD=$FAB/usbc-switch-fab.kicad_pcb
REV=A
ZIP=$FAB/usbc-switch-rev${REV}-gerbers.zip
[ -f "$SRC" ] || { echo "no $SRC - run ./route.sh first" >&2; exit 1; }
rm -rf "$FAB"; mkdir -p "$FAB/gerbers"
cp "$SRC" "$BOARD"; cp usbc-switch.kicad_dru "$FAB/usbc-switch-fab.kicad_dru"
# net classes (FINE) live in the project file - without it the DRC rule is inert
cp usbc-switch-routed.kicad_pro "$FAB/usbc-switch-fab.kicad_pro"

echo "== DRC (fab copy) =="
kicad-cli pcb drc --output "$FAB/drc-fab.rpt" --severity-error "$BOARD" >/dev/null
grep -E "Found" "$FAB/drc-fab.rpt"
grep -qE "Found 0 DRC violations" "$FAB/drc-fab.rpt" \
  && grep -qE "Found 0 unconnected pads" "$FAB/drc-fab.rpt" \
  && grep -qE "Found 0 Footprint errors" "$FAB/drc-fab.rpt" || {
    echo "DRC is not clean on the fab copy - not exporting" >&2; exit 1; }
grep -q "filled_polygon" "$BOARD" || { echo "pours are EMPTY - not exporting" >&2; exit 1; }

echo "== gerbers + drill =="
kicad-cli pcb export gerbers --output "$FAB/gerbers" \
    --layers "F.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,F.Paste,Edge.Cuts" \
    --subtract-soldermask "$BOARD" >/dev/null
kicad-cli pcb export drill --output "$FAB/gerbers" --format excellon \
    --excellon-units mm --excellon-separate-th \
    --generate-map --map-format gerberx2 "$BOARD" >/dev/null
P=usbc-switch-fab
missing=0
for f in "$P-F_Cu.gtl" "$P-B_Cu.gbl" "$P-F_Silkscreen.gto" "$P-B_Silkscreen.gbo" \
         "$P-F_Mask.gts" "$P-B_Mask.gbs" "$P-F_Paste.gtp" "$P-Edge_Cuts.gm1" \
         "$P-PTH.drl" "$P-NPTH.drl"; do
    if [ -s "$FAB/gerbers/$f" ]; then printf '   ok   %s\n' "$f"
    else printf '   MISS %s\n' "$f"; missing=$((missing+1)); fi
done
[ "$missing" -eq 0 ] || { echo "FAIL: $missing fab file(s) missing" >&2; exit 1; }
(cd "$FAB/gerbers" && zip -q -r "../$(basename "$ZIP")" .)

echo "== PCBA BOM + CPL (top: J1, J2) =="
kicad-cli pcb export pos --side front --format csv --units mm \
    --exclude-dnp -o "$FAB/pos-front.csv" "$BOARD" >/dev/null
python3 - "$FAB" "$REV" <<'PY'
import csv, sys
fab, rev = sys.argv[1], sys.argv[2]
LCSC = {"J1": ("USB-C plug, vertical, 24P, 3 A", "C168690"),
        "J2": ("USB-C socket, 16P, HRO TYPE-C-31-M-12", "C165948")}
rows = {r["Ref"]: r for r in csv.DictReader(open(f"{fab}/pos-front.csv"))}
missing = set(LCSC) - set(rows)
assert not missing, f"not on the front side: {missing}"
with open(f"{fab}/usbc-switch-rev{rev}-cpl.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    for ref in sorted(LCSC):
        r = rows[ref]
        w.writerow([ref, f'{float(r["PosX"]):.3f}mm', f'{float(r["PosY"]):.3f}mm',
                    "Top", f'{float(r["Rot"]):.0f}'])
with open(f"{fab}/usbc-switch-rev{rev}-bom.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
    for ref, (desc, part) in sorted(LCSC.items()):
        w.writerow([desc, ref, rows[ref]["Package"], part])
print("   BOM + CPL: J1 C168690, J2 C165948 (top only)")
PY

echo "== previews =="
for side in F B; do
  kicad-cli pcb export svg --output "$FAB/preview-$side.svg" \
      --layers "$side.Cu,$side.SilkS,$side.Mask,Edge.Cuts" --mode-single \
      --page-size-mode 2 --exclude-drawing-sheet $( [ $side = B ] && echo --mirror ) \
      "$BOARD" >/dev/null
  rsvg-convert -w 1000 -b white "$FAB/preview-$side.svg" -o "$FAB/preview-$side.png"
done
echo "OK: $ZIP"
