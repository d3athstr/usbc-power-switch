#!/usr/bin/env python3
"""Fill copper zones in a routed board using KiCad's own zone filler.

kicad-cli has no zone-fill command and its DRC ignores unfilled zones, so the
B.Cu GND pour contributes nothing to connectivity until it is filled. This
loads the board, runs pcbnew's ZONE_FILLER (the same algorithm the GUI uses,
with correct pad/track clearances), and saves. After this the pour bonds every
through-hole GND pad, so GND reads as one connected net in DRC — no reliance on
freerouting having routed GND into a single tree.

Usage: fill_zones.py <board.kicad_pcb>   (edits in place)
"""
import sys
import pcbnew

path = sys.argv[1]
board = pcbnew.LoadBoard(path)
zones = board.Zones()
pcbnew.ZONE_FILLER(board).Fill(zones)
board.Save(path)

# VERIFY BY COUNTING REAL COPPER, NOT BY ASKING THE ZONE.
# ZONE.IsFilled() returns True on a zone with zero filled_polygon blocks — the
# flag lies, and a straight gerber export of that board ships a BARE B.Cu with
# no ground pour and no warning anywhere. The only trustworthy check is the
# vertex count in the saved file.
text = open(path).read()
blocks = text.count("(filled_polygon")
verts = text.count("(xy ", text.find("(filled_polygon")) if blocks else 0

if blocks == 0:
    sys.exit(f"FAIL: {len(list(zones))} zone(s) declared but ZERO filled_polygon "
             f"blocks in {path} — the pour is empty. Do NOT export gerbers.")

print(f"filled {len(list(zones))} zone(s), {blocks} filled_polygon block(s), "
      f"~{verts} vertices, with pcbnew {pcbnew.Version()}")
