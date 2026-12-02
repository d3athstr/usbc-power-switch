#!/usr/bin/env python3
"""Copy the board and fence the power pours off from the autorouter.

    router_input.py board.kicad_pcb out/route-in.kicad_pcb

freerouting treats a plane as passable: on the first run it threaded signal
traces straight through VBUS_IN / VBUS_MID / VBUS_OUT, and the refill then
cut each pour into islands (RS1 lost its connection to J1). Here every
non-GND copper zone gets a matching keepout rule area (no tracks, no vias)
on its layer, in a COPY of the board used only to make the DSN. The SES is
imported into the original, so the keepouts never reach the fab file, and
pre-routed (locked) connections into the pours are untouched.
"""
import sys

import pcbnew

src, dst = sys.argv[1], sys.argv[2]
board = pcbnew.LoadBoard(src)
n = 0
for z in list(board.Zones()):
    if z.GetIsRuleArea() or z.GetNetname() in ("", "GND"):
        continue
    k = pcbnew.ZONE(board)
    k.SetIsRuleArea(True)
    k.SetDoNotAllowTracks(True)
    k.SetDoNotAllowVias(True)
    k.SetDoNotAllowPads(False)
    k.SetDoNotAllowCopperPour(False)
    k.SetDoNotAllowFootprints(False)
    k.SetLayer(z.GetLayer())
    k.Outline().AddOutline(z.Outline().Outline(0))
    board.Add(k)
    n += 1
# 0.7 mm keepout band inside the outline: freerouting only keeps its own
# trace clearance from the boundary, KiCad wants copper_edge_clearance.
box = board.GetBoardEdgesBoundingBox()
x0, y0, x1, y1 = box.GetLeft(), box.GetTop(), box.GetRight(), box.GetBottom()
w = pcbnew.FromMM(0.7)
for rx0, ry0, rx1, ry1 in ((x0, y0, x1, y0 + w), (x0, y1 - w, x1, y1),
                           (x0, y0, x0 + w, y1), (x1 - w, y0, x1, y1)):
    k = pcbnew.ZONE(board)
    k.SetIsRuleArea(True)
    k.SetDoNotAllowTracks(True)
    k.SetDoNotAllowVias(True)
    k.SetDoNotAllowPads(False)
    k.SetDoNotAllowCopperPour(False)
    k.SetDoNotAllowFootprints(False)
    k.SetLayerSet(pcbnew.LSET.AllCuMask())
    ol = k.Outline()
    ol.NewOutline()
    for px, py in ((rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1)):
        ol.Append(px, py)
    board.Add(k)
board.Save(dst)
print(f"router input: {n} keepout(s) over the power pours -> {dst}")
