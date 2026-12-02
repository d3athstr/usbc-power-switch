#!/usr/bin/env python3
"""Add GND stitching vias wherever BOTH layers' GND fill has room, then refill.

    stitch.py routed.kicad_pcb        (edits in place)

Routing slices the two GND pours into pieces; KiCad then deletes isolated
pieces (island removal), which strands the GND pads inside them. So: fill
with island removal OFF, drop a via on a 2.5 mm grid wherever a via-sized
circle (+0.2 mm) lies entirely inside the GND fill on F.Cu AND B.Cu (the
fill already keeps its clearance from every other net, so such a via can't
short anything), then restore island removal and refill.
"""
import math
import sys

import pcbnew

path = sys.argv[1]
board = pcbnew.LoadBoard(path)
VIA_D, VIA_DRILL, PITCH, MARGIN = 0.6, 0.3, 2.5, 0.2
gnd = {z.GetLayer(): z for z in board.Zones()
       if z.GetNetname() == "GND" and not z.GetIsRuleArea()}
assert set(gnd) == {pcbnew.F_Cu, pcbnew.B_Cu}, "need GND pours on both layers"
for z in gnd.values():
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)
pcbnew.ZONE_FILLER(board).Fill(board.Zones())

box = board.GetBoardEdgesBoundingBox()
x0, y0 = pcbnew.ToMM(box.GetLeft()), pcbnew.ToMM(box.GetTop())
x1, y1 = pcbnew.ToMM(box.GetRight()), pcbnew.ToMM(box.GetBottom())
r = VIA_D / 2 + MARGIN
holes = [(pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y),
          pcbnew.ToMM(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2)
         for p in board.GetPads() if p.GetDrillSize().x > 0]
holes += [(pcbnew.ToMM(v.GetPosition().x), pcbnew.ToMM(v.GetPosition().y),
           pcbnew.ToMM(v.GetDrillValue()) / 2)
          for v in board.GetTracks() if v.Type() == pcbnew.PCB_VIA_T]
net = gnd[pcbnew.F_Cu].GetNet()


def inside(z, layer, x, y, r=None):
    r = r if r is not None else VIA_D / 2 + MARGIN
    pts = [(x, y)] + [(x + r * math.cos(a), y + r * math.sin(a))
                      for a in [i * math.pi / 6 for i in range(12)]]
    return all(z.HitTestFilledArea(layer, pcbnew.VECTOR2I(
        pcbnew.FromMM(px), pcbnew.FromMM(py))) for px, py in pts)


added = 0
y = y0 + 1.25
while y < y1 - 1.0:
    x = x0 + 1.25
    while x < x1 - 1.0:
        ok = all(inside(z, lay, x, y) for lay, z in gnd.items())
        # hole-to-hole 0.25 mm (the fill does not model drill clearance)
        ok = ok and all(math.hypot(x - hx, y - hy) > hr + VIA_DRILL / 2 + 0.35
                        for hx, hy, hr in holes)
        if ok:
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
            v.SetWidth(pcbnew.FromMM(VIA_D))
            v.SetDrill(pcbnew.FromMM(VIA_DRILL))
            v.SetNet(net)
            board.Add(v)
            holes.append((x, y, VIA_DRILL / 2))
            added += 1
        x += PITCH
    y += PITCH

# Phase 2: every GND fill island that is not the main pour on its layer gets
# up to two vias on a 0.5 mm search grid, so the grid above can't miss a
# narrow island (an island stranded from its layer's main pour is otherwise
# only joined if a 2.5 mm grid point happens to land in it).
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
for lay, z in gnd.items():
    polys = z.GetFilledPolysList(lay)
    outlines = [polys.Outline(i) for i in range(polys.OutlineCount())]
    main = max(outlines, key=lambda o: o.Area())
    for ol in outlines:
        if ol is main:
            continue
        bb = ol.BBox()
        n = 0
        yy = pcbnew.ToMM(bb.GetTop()) + 0.25
        while yy < pcbnew.ToMM(bb.GetBottom()) and n < 2:
            xx = pcbnew.ToMM(bb.GetLeft()) + 0.25
            while xx < pcbnew.ToMM(bb.GetRight()) and n < 2:
                if (ol.PointInside(pcbnew.VECTOR2I(pcbnew.FromMM(xx), pcbnew.FromMM(yy)))
                        and all(inside(zz, ll, xx, yy, VIA_D / 2 + 0.05) for ll, zz in gnd.items())
                        and all(math.hypot(xx - hx, yy - hy) > hr + VIA_DRILL / 2 + 0.35
                                for hx, hy, hr in holes)):
                    v = pcbnew.PCB_VIA(board)
                    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(xx), pcbnew.FromMM(yy)))
                    v.SetWidth(pcbnew.FromMM(VIA_D))
                    v.SetDrill(pcbnew.FromMM(VIA_DRILL))
                    v.SetNet(net)
                    board.Add(v)
                    holes.append((xx, yy, VIA_DRILL / 2))
                    added += 1
                    n += 1
                    xx += 1.5
                xx += 0.25
            yy += 0.25

for z in gnd.values():
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
board.Save(path)
print(f"stitch: {added} GND via(s) added, pours refilled")
