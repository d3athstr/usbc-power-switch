#!/usr/bin/env python3
"""Generate the USB-C inline power switch PCB (rev A) with the pcbnew API.

    python3 gen_pcb.py            -> usbc-switch.kicad_pcb (placed, pre-routed
                                     plug fan-out, zones; signals UNROUTED)
    ./route.sh                    -> usbc-switch-routed.kicad_pcb (fab this)

The netlist is NOT duplicated here: it is read from the schematic via
`kicad-cli sch export netlist`, so the board cannot drift from gen.py.

Why pcbnew and not the text-template + kicad_dsn.py bridge the other boards
use: this board has parts on BOTH sides and rotated parts, which that bridge
does not model. pcbnew.ExportSpecctraDSN / ImportSpecctraSES are KiCad's own
GUI code paths and handle flip + rotation correctly.

PHYSICAL STACK (60 W "puck" build):
  * TOP (F.Cu) faces the charger. Only JLC-placed parts live there: J1, the
    vertical plug (C168690, 11.8 mm tall; ~6.7 mm of it goes into the charger,
    so ~5 mm of clearance remains between this face and the charger), and J2,
    the HRO socket (3.3 mm tall) at the bottom edge with its mouth overhanging.
  * BOTTOM (B.Cu) carries every hand-soldered part. THT leads come through
    to the top and are trimmed flush there, away from the J1 body.
  * J1A / J2A are the 100 W pigtail pads (DNP in the 60 W build).

PLUG FAN-OUT (0.5 mm pitch) is pre-routed here, not left to the router:
  * VBUS: A4 sits directly opposite B9 and A9 opposite B4, so one via in the
    0.91 mm channel between the rows joins each pair (0.6/0.3 via, >=0.27 mm
    from the neighbouring pads), and both vias drop to the B.Cu VBUS_IN pour.
  * GND: A1/B12 and A12/B1 are likewise opposite; same trick, plus the shell
    legs and the two locating-peg holes (now GND-plated) tie the plug to the
    pours on both layers.
  * CC1 (A5), D+ (A6), D- (A7) leave row A upwards between the two shell
    slots; CC2 (B5) leaves row B downwards, jogging past the bottom slot.
    Each ends in a via the router picks up from.
"""
import math
import os
import subprocess
import xml.etree.ElementTree as ET

import pcbnew

os.chdir(os.path.dirname(os.path.abspath(__file__)))

PROJ = "usbc-switch"
KFP = "/usr/share/kicad/footprints"
OX, OY = 100.0, 100.0           # board origin on the page
BW, BH = 50.0, 51.0             # outline (51: bottom-edge corridor to J2A)

# Track/via rules. JLC 2-layer standard: 0.127 mm trace/space, 0.3 mm via
# drill. FINE nets run at 0.15/0.15 only because they must leave the 0.5 mm
# plug; everything else gets 0.25/0.2.
VIA_D, VIA_DRILL = 0.6, 0.3
FINE_W, FINE_CLR = 0.127, 0.13     # see usbc-switch.kicad_dru
SIG_W, SIG_CLR = 0.25, 0.2
FINE_NETS = ("CC1", "CC2", "D+", "D-")
POWER_NETS = ("VBUS_IN", "VBUS_MID", "VBUS_OUT", "GND")

# ref: (side, x, y, rot)   board-relative mm, top view. side "B" = flipped.
PLACE = {
    # --- top: JLC-placed connectors + pigtail pads (THT, both layers) ---
    # Power column at x = 17: J1A -> J1 -> RS1 -> Q1 -> J2, top to bottom.
    "J1A": ("F", 17.0, 9.0, 180),     # zip-tie holes toward the top edge
    "J1":  ("F", 17.0, 19.5, 0),
    "J2":  ("F", 17.0, BH - 3.0, 0),  # mouth overhangs the bottom edge
    "J2A": ("F", 38.5, 39.3, 0),      # VBUS pad (leftmost) nearest Q1
    # --- bottom: power path ---
    "RS1": ("B", 17.0, 27.0, 270),    # VBUS_IN pad up (toward J1)
    "Q1":  ("B", 17.0, 35.0, 270),    # source row up, gate pin 4 at right
    # --- bottom, left of the column: current sense ---
    "U2":  ("B", 8.0, 27.0, 180),     # IN+/IN- (pins 8/7) face RS1
    "C1":  ("B", 10.0, 32.5, 0),
    # --- bottom, right of the column: gate drive ---
    "D1":  ("B", 23.0, 26.5, 270),    # cathode (VBUS_MID) up, anode = gate
    "R1":  ("B", 27.5, 26.5, 270),
    "R2":  ("B", 27.5, 32.0, 270),
    "Q2":  ("B", 24.5, 38.5, 0),
    # R3/R4/R5 stand in a row on 3.1 mm pitch, pads at y 41.9/44.44, which
    # leaves y 46-49 clear for the J2 -> J2A CC1/D+/D- lanes (pre-routed).
    "R3":  ("B", 23.0, 41.9, 270),
    "R4":  ("B", 26.1, 41.9, 270),
    "R5":  ("B", 29.2, 41.9, 270),
    # --- bottom, MCU + its neighbours ---
    # XIAO rotated 180: on the bottom it is mirrored, and at 0 deg its signal
    # column (D0-D5) faced the right edge, away from everything it drives;
    # the router failed a different long net on every run. Its USB-C now faces
    # into the board - it is socketed, so pull it to flash (OTA after that).
    "U1":  ("B", 40.0, 11.3, 180),
    "J3":  ("B", 28.5, 2.0, 0),       # buck module header
    "C2":  ("B", 28.6, 14.5, 0),
    "SW1": ("B", 47.5, 26.0, 0),
    "JP1": ("B", 36.5, 26.0, 90),
    # R6 pad 1 sits inside the F.Cu VBUS_OUT pour, so the divider needs no
    # trace into the power path.
    "R6":  ("B", 35.0, 36.0, 90),
    "R7":  ("B", 32.7, 30.0, 0),
    # I2C pull-ups beside U2
    "R8":  ("B", 6.5, 37.0, 0),
    "R9":  ("B", 6.5, 40.5, 0),
}


def mm(v):
    return pcbnew.FromMM(v)


def P(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


# ------------------------------------------------------------------ netlist
def netlist():
    xml = "out/netlist.xml"
    os.makedirs("out", exist_ok=True)
    subprocess.run(["kicad-cli", "sch", "export", "netlist", "--format",
                    "kicadxml", "-o", xml, f"{PROJ}.kicad_sch"],
                   check=True, capture_output=True)
    root = ET.parse(xml).getroot()
    comps = {}
    for c in root.iter("comp"):
        fields = {f.get("name"): (f.text or "") for f in c.iter("field")}
        props = {p.get("name"): p.get("value") for p in c.iter("property")}
        comps[c.get("ref")] = {
            "value": c.findtext("value"),
            "fp": c.findtext("footprint"),
            "dnp": "dnp" in props or fields.get("DNP", "") not in ("", "0"),
        }
    pinnet = {}
    for n in root.iter("net"):
        name = n.get("name").lstrip("/")
        if name.startswith("unconnected-"):
            continue
        for node in n.iter("node"):
            pinnet[(node.get("ref"), node.get("pin"))] = name
    return comps, pinnet


def load_fp(fpid):
    lib, name = fpid.split(":")
    path = "lib.pretty" if lib == "usbsw" else f"{KFP}/{lib}.pretty"
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise SystemExit(f"footprint not found: {fpid}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


# ------------------------------------------------------------------ helpers
def seg(board, net, layer, pts, w, locked=True):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(P(x1, y1))
        t.SetEnd(P(x2, y2))
        t.SetWidth(mm(w))
        t.SetLayer(layer)
        t.SetNet(net)
        t.SetLocked(locked)
        board.Add(t)


def via(board, net, x, y, locked=True):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(P(x, y))
    v.SetWidth(mm(VIA_D))
    v.SetDrill(mm(VIA_DRILL))
    v.SetNet(net)
    v.SetLocked(locked)
    board.Add(v)


def zone(board, net, layer, pts, prio, connect, clr=0.2, minw=0.2,
         name=""):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    ol = z.Outline()
    ol.NewOutline()
    for x, y in pts:
        ol.Append(mm(OX + x), mm(OY + y))
    z.SetAssignedPriority(prio)
    z.SetPadConnection(connect)
    z.SetLocalClearance(mm(clr))
    z.SetMinThickness(mm(minw))
    z.SetThermalReliefGap(mm(0.3))
    z.SetThermalReliefSpokeWidth(mm(0.6))
    if name:
        z.SetZoneName(name)
    board.Add(z)
    return z


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def pad_xy(fp, num):
    """Board-relative centres of every pad `num` on footprint fp."""
    out = []
    for p in fp.Pads():
        if p.GetNumber() == num:
            v = p.GetPosition()
            out.append((pcbnew.ToMM(v.x) - OX, pcbnew.ToMM(v.y) - OY))
    return out


# ------------------------------------------------------------------ build
def main():
    comps, pinnet = netlist()
    board = pcbnew.BOARD()
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)

    # Net classes: Default = signals; FINE = plug escapes.
    ns = ds.m_NetSettings
    dflt = ns.GetDefaultNetclass()
    dflt.SetTrackWidth(mm(SIG_W))
    dflt.SetClearance(mm(SIG_CLR))
    dflt.SetViaDiameter(mm(VIA_D))
    dflt.SetViaDrill(mm(VIA_DRILL))
    fine = pcbnew.NETCLASS("FINE")
    fine.SetTrackWidth(mm(FINE_W))
    fine.SetClearance(mm(FINE_CLR))
    fine.SetViaDiameter(mm(VIA_D))
    fine.SetViaDrill(mm(VIA_DRILL))
    ns.SetNetclass("FINE", fine)
    for n in FINE_NETS:
        ns.SetNetclassPatternAssignment(n, "FINE")
    ds.m_MinClearance = mm(0.127)
    ds.m_TrackMinWidth = mm(0.127)
    ds.m_ViasMinSize = mm(0.5)
    ds.m_MinThroughDrill = mm(0.3)
    ds.m_CopperEdgeClearance = mm(0.3)
    ds.m_HoleToHoleMin = mm(0.25)

    nets = {}
    for name in sorted(set(pinnet.values())):
        ni = pcbnew.NETINFO_ITEM(board, name)
        board.Add(ni)
        nets[name] = ni

    fps = {}
    for ref, c in sorted(comps.items()):
        if not c["fp"]:
            continue
        if ref not in PLACE:
            raise SystemExit(f"{ref} has no placement")
        side, x, y, rot = PLACE[ref]
        fp = load_fp(c["fp"])
        fp.SetReference(ref)
        fp.SetValue(c["value"])
        board.Add(fp)            # Flip() segfaults on a parentless footprint
        fp.SetPosition(P(x, y))
        fp.SetOrientationDegrees(rot)
        if side == "B":
            fp.Flip(P(x, y), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        if c["dnp"]:
            fp.SetDNP(True)
            fp.SetExcludedFromBOM(True)
            fp.SetExcludedFromPosFiles(True)
        for p in fp.Pads():
            n = pinnet.get((ref, p.GetNumber()))
            if n:
                p.SetNet(nets[n])
            # J1/J2 are reflowed by JLC, not hand-soldered: tie them to the
            # pours solidly (their slotted shell legs starve thermal spokes).
            if ref in ("J1", "J2", "U2", "C2", "J1A", "J2A", "J3"):
                p.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        fps[ref] = fp

    # ---- outline (+ inset ring on Eco1.User, honoured by kicad_dsn only) ---
    for (x1, y1), (x2, y2) in zip(rect(0, 0, BW, BH),
                                  rect(0, 0, BW, BH)[1:] + [(0, 0)]):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetStart(P(x1, y1))
        s.SetEnd(P(x2, y2))
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(mm(0.1))
        board.Add(s)

    def ys(fp, net):
        return [pcbnew.ToMM(p.GetPosition().y) - OY for p in fp.Pads()
                if p.GetNetname() == net]

    def xs(fp, net):
        return [pcbnew.ToMM(p.GetPosition().x) - OX for p in fp.Pads()
                if p.GetNetname() == net]

    # ---- J1 fan-out (pre-routed, locked) ----
    F, B = pcbnew.F_Cu, pcbnew.B_Cu
    jx, jy = PLACE["J1"][1], PLACE["J1"][2]
    # VBUS / GND pair vias in the inter-row channel
    for (pa, pb, net) in (("A4", "B9", "VBUS_IN"), ("A9", "B4", "VBUS_IN"),
                          ("A1", "B12", "GND"), ("A12", "B1", "GND")):
        (ax, ay), = pad_xy(fps["J1"], pa)
        (bx, by), = pad_xy(fps["J1"], pb)
        assert abs(ax - bx) < 0.05, (pa, pb, ax, bx)
        seg(board, nets[net], F, [(ax, ay), (bx, by)], 0.3)
        via(board, nets[net], ax, (ay + by) / 2)
    # J1's right-hand GND (A1/B12 via, shell leg, peg hole) gets boxed in by
    # the CC/D escapes on F.Cu and sits over the VBUS_IN pour on B.Cu, so it
    # was stranded once. Tie it out to a GND via beside the column.
    seg(board, nets["GND"], F, [(jx + 4.01, jy), (jx + 6.5, jy)], 0.4)
    via(board, nets["GND"], jx + 6.5, jy)
    # Row A signals up between the shell slots; row B CC2 down past the slot.
    (a5x, a5y), = pad_xy(fps["J1"], "A5")
    (a6x, _), = pad_xy(fps["J1"], "A6")
    (a7x, _), = pad_xy(fps["J1"], "A7")
    (b5x, b5y), = pad_xy(fps["J1"], "B5")
    top = min(a5y, b5y)          # row A is the upper row (negative y)
    bot = max(a5y, b5y)
    if a5y > b5y:                # row order sanity: A must be on top
        raise SystemExit("J1 row A is not the upper row - fan-out assumes it")
    pe = 0.475                   # pad half-length
    ytop = top - pe              # pad end, row A
    yslot = jy - 2.8 - 0.4       # top edge of the upper shell slots
    escape_y = jy - 4.6          # via row above the slots
    # three lanes at -0.45, 0, +0.45 through the 1.7 mm slot gap
    lanes = {"CC1": (a5x, 0.45), "D+": (a6x, 0.0), "D-": (a7x, -0.45)}
    vx = {"CC1": 1.2, "D+": 0.0, "D-": -1.2}
    for net, (px, lx) in lanes.items():
        X = jx + lx
        seg(board, nets[net], F, [(px, ytop), (px, ytop - 0.25),
                                  (X, ytop - 0.6), (X, yslot - 0.4),
                                  (jx + vx[net], escape_y)], FINE_W)
        via(board, nets[net], jx + vx[net], escape_y)
    # CC2: B5 sits right below the bottom shell slot's left end, so it runs
    # down only as far as the 1 mm gap between the pad ends and the slot,
    # goes left under B4/B3's ends (0.17 mm clear of both), then drops to a
    # via left of the slot and clear of RS1's VBUS_IN pad.
    ybot = bot + pe
    ylane = jy + 2.12             # 0.15 to B4 end, 0.21 to slot
    seg(board, nets["CC2"], F, [(b5x, ybot), (b5x, ylane),
                                (jx - 1.7, ylane), (jx - 2.1, jy + 3.2)],
        FINE_W)
    via(board, nets["CC2"], jx - 2.1, jy + 3.2)

    # J2 D+/D- crossover (the receptacle interleaves B7 A6 A7 B6). Each net
    # pair drops to two vias under J2's body and is joined on B.Cu:
    # D+ (A6, B6) at the first via row, D- (B7, A7) one row lower, its A7
    # lane passing between the D+ vias with 0.14 mm each side.
    j2 = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x) - OX,
                          pcbnew.ToMM(p.GetPosition().y) - OY)
          for p in fps["J2"].Pads()}
    pend = j2["A6"][1] + 0.725                  # bottom end of the pad row
    r_dp, r_dm = pend + 0.95, pend + 1.95
    for net, pads, ry in (("D+", ("A6", "B6"), r_dp), ("D-", ("B7", "A7"), r_dm)):
        for pn in pads:
            px = j2[pn][0]
            seg(board, nets[net], F, [j2[pn], (px, ry)], FINE_W)
            via(board, nets[net], px, ry)
        seg(board, nets[net], B, [(j2[pads[0]][0], ry), (j2[pads[1]][0], ry)],
            FINE_W)

    # CC1 at J2 A5 drops beside the D- vias to its own via (router gave up
    # on it twice).
    seg(board, nets["CC1"], F, [j2["A5"], (j2["A5"][0], r_dm + 1.0)], FINE_W)
    via(board, nets["CC1"], j2["A5"][0], r_dm + 1.0)
    seg(board, nets["CC2"], F, [j2["B5"], (j2["B5"][0], r_dm + 1.0)], FINE_W)
    via(board, nets["CC2"], j2["B5"][0], r_dm + 1.0)
    # Q2 source (GND, SMD on B.Cu): via straight down to the F.Cu GND plane,
    # which is free below the (4.6 mm) VBUS_OUT_F2 band.
    q2s = [(pcbnew.ToMM(p.GetPosition().x) - OX, pcbnew.ToMM(p.GetPosition().y) - OY)
           for p in fps["Q2"].Pads() if p.GetNetname() == "GND"][0]
    seg(board, nets["GND"], B, [q2s, (q2s[0] + 1.4, q2s[1])], 0.4)
    via(board, nets["GND"], q2s[0] + 1.4, q2s[1])

    # J2 -> J2A (100 W output pigtail) CC1 / D+ / D-. The router reached at
    # most two of the three on any run: J2A's pads sit in a pocket walled by
    # the F.Cu VBUS_OUT band, the gate-drive parts and J2A's own zip-tie
    # holes. Fixed lanes: D+ and D- on B.Cu between J2's shell legs, then
    # along the bottom edge under the tie holes; CC1 the same way on F.Cu.
    pj = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x) - OX,
                          pcbnew.ToMM(p.GetPosition().y) - OY)
          for p in fps["J2A"].Pads() if p.GetNumber()}
    (p3x, p3y), (p4x, p4y), (p5x, p5y) = pj["3"], pj["4"], pj["5"]
    dp_l, dm_l = r_dp + 0.62, r_dm + 0.22     # between J2's shell legs
    dp_c, dm_c = BH - 3.6, BH - 3.0           # under J2A's tie holes
    seg(board, nets["D+"], B, [(j2["B6"][0], r_dp), (j2["B6"][0] + 0.65, dp_l),
                               (23.6, dp_l), (24.3, dp_c),
                               (p4x + 0.75, dp_c), (p4x + 0.75, p4y + 1.0),
                               (p4x, p4y)], FINE_W)
    seg(board, nets["D-"], B, [(j2["A7"][0], r_dm), (j2["A7"][0] + 0.65, dm_l),
                               (22.6, dm_l), (23.3, dm_c),
                               (p5x - 1.09, dm_c), (p5x - 1.09, p5y + 1.3),
                               (p5x, p5y)], FINE_W)
    cc_y0 = r_dm + 1.57
    seg(board, nets["CC1"], F, [(j2["A5"][0], r_dm + 1.0),
                                (j2["A5"][0] + 0.55, cc_y0), (19.4, cc_y0),
                                (20.15, dp_l + 1.2), (p3x - 0.9, dp_l + 1.2),
                                (p3x - 0.9, p3y + 1.0), (p3x, p3y)], FINE_W)

    # ---- zones ----
    full = pcbnew.ZONE_CONNECTION_FULL
    therm = pcbnew.ZONE_CONNECTION_THERMAL

    (ry_in,), (ry_mid,) = ys(fps["RS1"], "VBUS_IN"), ys(fps["RS1"], "VBUS_MID")
    assert ry_in < ry_mid, "RS1 VBUS_IN pad must face J1 (upwards)"
    qs, qd = ys(fps["Q1"], "VBUS_MID"), ys(fps["Q1"], "VBUS_OUT")
    assert max(qs) < min(qd), "Q1 source pins must face RS1 (upwards)"
    (gx,), = [xs(fps["Q1"], "Q1_GATE")]
    assert gx > jx, "Q1 gate pin must face the gate-drive parts (right)"
    (u7x,), (u8x,) = xs(fps["U2"], "VBUS_MID"), xs(fps["U2"], "VBUS_IN")
    assert u7x > PLACE["U2"][1] and u8x > PLACE["U2"][1], \
        "U2 IN+/IN- must face RS1 (right)"
    (j1a_vx,), (j1a_vy,) = xs(fps["J1A"], "VBUS_IN"), ys(fps["J1A"], "VBUS_IN")
    (j2a_vx,), (j2a_vy,) = xs(fps["J2A"], "VBUS_OUT"), ys(fps["J2A"], "VBUS_OUT")
    j2_pad_top = min(ys(fps["J2"], "VBUS_OUT")) - 0.575   # SMD pad top edge

    cx0, cx1 = jx - 4.5, jx + 4.5          # power column on B.Cu
    # VBUS_IN: J1's two channel vias -> RS1 pad 1, plus a tongue up to the
    # J1A pigtail pad (the 100 W input). The bottom shell slot sits between
    # the vias and RS1; current goes round it on the right (3 mm wide).
    zone(board, nets["VBUS_IN"], B,
         rect(cx0, 13.0, cx1 + 1.0, ry_in + 1.2), 3, full, name="VBUS_IN_B")
    zone(board, nets["VBUS_IN"], B,
         rect(j1a_vx - 3.9, j1a_vy - 2.5, j1a_vx + 2.2, 14.0), 4, full,
         name="VBUS_IN_B2")
    # VBUS_MID: RS1 pad 2 -> Q1 sources (pins 1-3).
    zone(board, nets["VBUS_MID"], B,
         rect(cx0, ry_mid - 1.2, cx1, max(qs) + 1.0), 3, full,
         name="VBUS_MID_B")
    # VBUS_OUT: Q1 drains -> via row -> F.Cu pour that takes in J2's VBUS
    # pads and runs right to J2A's pad (the 100 W output, 5 A, ~6 mm wide).
    vrow = j2_pad_top - 0.95
    zone(board, nets["VBUS_OUT"], B,
         rect(cx0, min(qd) - 1.0, cx1, vrow + 0.8), 3, full,
         name="VBUS_OUT_B")
    zone(board, nets["VBUS_OUT"], F,
         rect(cx0, min(qd) - 1.0, cx1 + 0.5, j2_pad_top + 0.3), 3, full,
         name="VBUS_OUT_F")
    zone(board, nets["VBUS_OUT"], F,
         rect(cx1 - 0.5, min(qd) - 1.0, 36.3, j2a_vy - 0.7), 4, full,
         name="VBUS_OUT_F2")
    for qx in xs(fps["Q1"], "VBUS_OUT"):
        via(board, nets["VBUS_OUT"], qx, vrow)
    # ---- pre-routed connections INTO the pours (router keeps out of them) --
    # INA219 Kelvin taps land on the inner edges of RS1's pads. U2 sits with
    # IN- (pin 7) above IN+ (pin 8) but RS1 has VBUS_IN on top, so IN+ hops
    # over IN- on F.Cu.
    (u8y,), (u7y,) = ys(fps["U2"], "VBUS_IN"), ys(fps["U2"], "VBUS_MID")
    k_in, k_mid = ry_in + 0.55, ry_mid - 0.45
    seg(board, nets["VBUS_IN"], B, [(u8x, u8y), (12.0, u8y)], SIG_W)
    via(board, nets["VBUS_IN"], 12.0, u8y)
    seg(board, nets["VBUS_IN"], F, [(12.0, u8y), (12.0, k_in + 0.3)], SIG_W)
    via(board, nets["VBUS_IN"], 12.0, k_in + 0.3)
    seg(board, nets["VBUS_IN"], B, [(12.0, k_in + 0.3), (12.6, k_in),
                                    (jx - 1.0, k_in)], SIG_W)
    seg(board, nets["VBUS_MID"], B, [(u7x, u7y), (12.6, u7y), (14.8, k_mid),
                                     (jx - 1.0, k_mid)], SIG_W)
    # U2's GND pins 6 (right row, boxed in by the Kelvin taps) and 1/2 (left
    # row) tie together under the body, with a via to the F.Cu GND plane.
    u2 = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x) - OX,
                          pcbnew.ToMM(p.GetPosition().y) - OY)
          for p in fps["U2"].Pads()}
    ux = PLACE["U2"][1]
    seg(board, nets["GND"], B, [u2["6"], (ux + 0.6, u2["6"][1]),
                                (ux - 0.6, u2["2"][1]), u2["2"], u2["1"]],
        SIG_W)
    via(board, nets["GND"], ux, u2["1"][1] - 0.2)
    # I2C, U2 (left of the power column) -> XIAO left pin column. The power
    # column is fenced off on B.Cu from y 13 down, and its F.Cu side carries
    # the CC/D runs, so the router failed SDA or SCL on most runs. Fixed
    # lanes instead: B.Cu up the left edge, along y 11.5 / 12.3 above the
    # column (below the J1A pads), F.Cu across to the XIAO. SCL is on XIAO
    # D4 and SDA on D5 (swapped vs the XIAO's labels, see gen.py) so the
    # lanes never cross.
    (u1scl_x,), (u1scl_y,) = xs(fps["U1"], "SCL"), ys(fps["U1"], "SCL")
    (u1sda_x,), (u1sda_y,) = xs(fps["U1"], "SDA"), ys(fps["U1"], "SDA")
    assert u1sda_y < u1scl_y, "SDA must land on the upper XIAO pin"
    (u2scl,), (u2sda,) = [u2["4"]], [u2["3"]]
    assert u2scl[1] < u2sda[1]
    for net, (px, py), xl, yl, xv, xa in (
            ("SDA", u2sda, 3.4, 11.5, 18.6, u1scl_x - 2.48),
            ("SCL", u2scl, 4.3, 12.3, 19.2, u1scl_x - 1.68)):
        ty = u1sda_y if net == "SDA" else u1scl_y
        seg(board, nets[net], B, [(px, py), (xl + 1.2, py) if net == "SDA"
                                  else (px - 1.0, py - 1.0),
                                  (xl, py - 1.2) if net == "SDA"
                                  else (xl, py - 1.0 - (px - 1.0 - xl)),
                                  (xl, yl + 0.8), (xl + 0.8, yl), (xv, yl)],
            SIG_W)
        via(board, nets[net], xv, yl)
        seg(board, nets[net], F, [(xv, yl), (xa - 0.6, yl), (xa, yl - 0.6),
                                  (xa, ty + 0.6), (xa + 0.6, ty),
                                  (u1sda_x, ty)], SIG_W)
    # Gate network: Q1 pin 4 -> D1 anode -> R2 -> R1, plus D1/R1 cathode
    # side into the VBUS_MID pour.
    (gy,) = ys(fps["Q1"], "Q1_GATE")
    d1 = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x) - OX,
                          pcbnew.ToMM(p.GetPosition().y) - OY)
          for p in fps["D1"].Pads()}
    r1 = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x) - OX,
                          pcbnew.ToMM(p.GetPosition().y) - OY)
          for p in fps["R1"].Pads()}
    r2 = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x) - OX,
                          pcbnew.ToMM(p.GetPosition().y) - OY)
          for p in fps["R2"].Pads()}
    seg(board, nets["Q1_GATE"], B, [(gx, gy), (d1["2"][0] - 1.0, gy),
                                    d1["2"], (r2["1"][0], d1["2"][1]),
                                    r2["1"], r1["2"]], 0.4)
    seg(board, nets["VBUS_MID"], B, [r1["1"], d1["1"],
                                     (cx1 - 0.4, ry_mid - 0.6),
                                     (cx1 - 1.0, ry_mid + 0.2)], 0.5)
    # Buck module feed: J3 pin 1 into the J1A tongue of the VBUS_IN pour.
    j3 = {p.GetNumber(): (pcbnew.ToMM(p.GetPosition().x) - OX,
                          pcbnew.ToMM(p.GetPosition().y) - OY)
          for p in fps["J3"].Pads()}
    assert j3["1"][1] < j3["2"][1], "J3 pin 1 must be the top pin"
    seg(board, nets["VBUS_IN"], B, [j3["1"], (j1a_vx + 1.6, j3["1"][1] + 3.5),
                                    (j1a_vx + 1.2, j1a_vy - 1.5)], 0.6)

    # GND everywhere else, both layers
    for lay in (F, B):
        zone(board, nets["GND"], lay, rect(0.3, 0.3, BW - 0.3, BH - 0.3),
             1, therm, name="GND")

    # Zones are filled by fill_zones.py on the reloaded file: filling (and
    # interpreter teardown) on a board built in-process segfaults pcbnew 9.0.8.
    board.Save(f"{PROJ}.kicad_pcb")
    print(f"wrote {PROJ}.kicad_pcb: {len(fps)} footprints, "
          f"{len(nets)} nets, {BW:g} x {BH:g} mm")


if __name__ == "__main__":
    main()
