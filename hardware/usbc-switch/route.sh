#!/bin/bash
# Regenerate and autoroute the USB-C inline switch, end to end.
#
#   ./route.sh     -> usbc-switch-routed.kicad_pcb   (fab from this one)
#
# usbc-switch.kicad_pcb is the generated, UNROUTED board (placement, plug
# fan-out, power pours). Needs KiCad 9, OpenJDK 17 (full JRE), xvfb, and
# freerouting at /opt/freerouting/freerouting.jar.
set -euo pipefail
cd "$(dirname "$0")"
FR=/opt/freerouting/freerouting.jar
mkdir -p out

echo "== generate =="
python3 gen.py >/dev/null
python3 gen_pcb.py
python3 fill_zones.py usbc-switch.kicad_pcb


echo "== autoroute =="
# Queue behind any other session's freerouting (it starves under memory
# pressure and exits without writing a .ses). Bracket trick: pgrep -f would
# otherwise match this shell.
while pgrep -f "[f]reerouting" >/dev/null; do
    echo "   another freerouting instance is running - waiting 30s"; sleep 30
done
route() {   # $1 = board to route, $2 = output board
    python3 router_input.py "$1" out/route-in.kicad_pcb
    python3 specctra.py export out/route-in.kicad_pcb out/usbc-switch.dsn
    rm -f out/usbc-switch.ses
    timeout 900 xvfb-run -a java -jar "$FR" \
        -de out/usbc-switch.dsn -do out/usbc-switch.ses -mp 100 -mt 1 \
        > out/fr.log 2>&1 || true
    # Assert the artifact, not the log.
    [ -s out/usbc-switch.ses ] || {
        echo "FAIL: freerouting wrote no .ses"; tail -5 out/fr.log; exit 1; }
    python3 specctra.py import "$1" out/usbc-switch.ses "$2"
}
cp usbc-switch.kicad_dru usbc-switch-routed.kicad_dru   # DRC rules travel by filename
route usbc-switch.kicad_pcb usbc-switch-routed.kicad_pcb
# freerouting 1.9 drops a different net or two on most runs. Re-run it over
# the routed board (existing tracks kept) until no SIGNAL net is open. GND
# islands are left for stitch.py.
open_signals() {
    kicad-cli pcb drc --output out/drc-pass.rpt --severity-error \
        usbc-switch-routed.kicad_pcb >/dev/null
    python3 - <<'PY'
import re
rpt = open("out/drc-pass.rpt").read()
blocks = rpt.split("[unconnected_items]")[1:]
nets = set()
for b in blocks:
    nets |= set(re.findall(r"\[([^\]]+)\]", b.split("\n[", 1)[0])) - {"GND"}
print(len(nets), " ".join(sorted(nets)))
PY
}
for pass in 2 3 4 5; do
    read -r n names < <(open_signals)
    [ "$n" = 0 ] && break
    echo "== autoroute pass $pass ($n open: $names) =="
    route usbc-switch-routed.kicad_pcb usbc-switch-routed.kicad_pcb
done

echo "== GND stitching + fill =="
python3 stitch.py usbc-switch-routed.kicad_pcb

echo "== DRC =="
kicad-cli pcb drc --output out/drc.rpt --severity-error \
    usbc-switch-routed.kicad_pcb >/dev/null
grep -E "Found" out/drc.rpt
grep -qE "Found 0 DRC violations" out/drc.rpt \
  && grep -qE "Found 0 unconnected pads" out/drc.rpt \
  && grep -qE "Found 0 Footprint errors" out/drc.rpt || {
    echo "FAIL: DRC is not clean - see out/drc.rpt"; exit 1; }
echo "OK: routed board is DRC-clean"
