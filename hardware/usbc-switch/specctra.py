#!/usr/bin/env python3
"""pcbnew's own Specctra bridge (handles flipped + rotated parts).

    specctra.py export board.kicad_pcb out.dsn
    specctra.py import board.kicad_pcb in.ses routed.kicad_pcb
"""
import sys

import pcbnew

mode, src = sys.argv[1], sys.argv[2]
board = pcbnew.LoadBoard(src)
if mode == "export":
    ok = pcbnew.ExportSpecctraDSN(board, sys.argv[3])
elif mode == "import":
    ok = pcbnew.ImportSpecctraSES(board, sys.argv[3])
    if ok:
        board.Save(sys.argv[4])
else:
    sys.exit(__doc__)
if not ok:
    sys.exit(f"pcbnew Specctra {mode} FAILED")
print(f"specctra {mode} ok")
