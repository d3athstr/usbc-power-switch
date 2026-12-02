#!/usr/bin/env python3
"""Generate the USB-C inline power switch symbol library + schematic (rev A).

Re-run to regenerate; outputs are not hand-edited. Machinery copied from the
Power Warden carrier generator (!Techtaria/warden/hardware/warden-carrier/gen.py).

WHAT IT IS
  An inline USB-C power switch + power monitor, controlled from Home Assistant
  via ESPHome on a XIAO ESP32-C6. TWO BUILD VARIANTS on the same board:

  60 W (default, JLC places J1 + J2 - the ONLY machine-placed parts):
    charger <= J1 vertical USB-C PLUG  -> RS1 -> Q1 -> J2 USB-C SOCKET => any C-C cable => device
    J1.A5 -> CC1 -> J2.A5,  J1.B5 (VCONN) -> CC2 -> J2.B5  (straight: works in every
    orientation because the charger picks whichever of its CC pins sees Rd).
    J1 (C168690) is rated 3 A -> 60 W. The firmware MUST trip the output above
    ~3.2 A sustained: a 5 A e-marked cable in J2 lets the charger offer 5 A.
    JP1 (solder jumper, D3/GPIO21 to GND) tells the firmware which build it is:
    OPEN = 60 W (trip ~3.2 A), BRIDGED = 100 W mod (trip ~5.2 A).

  100 W (mod): order the board WITHOUT J1/J2 and solder the two halves of one
    cut 100 W / 5 A e-marked cable to J1A / J2A (pigtail pads, same nets).
    E-marker half on J1A. CC wire -> CC1 on both sides.

FORM FACTOR (2026-12-02, Don chose "option 1"): J1 is a VERTICAL plug, so the
  board lies flat across the charger face ("puck"). J1 + J2 on the TOP side
  (single-sided JLC Economic PCBA); J2 exits sideways at a board edge. Every
  hand-soldered part (XIAO, SOICs, THT) goes on the BOTTOM side, away from the
  charger. Keep top-side height under the plug's stand-off.

100 W VARIANT - WHY PIGTAILS (2026-12-02)
  * One 100 W / 5 A e-marked USB 2.0 C-to-C cable is CUT IN HALF. Each half is
    soldered to J1A / J2A (J1/J2 not fitted). Electrically the finished unit IS that cable with a
    switch in VBUS: one CC wire end to end, the e-marker still in a plug, both
    ends plugs (so orientation never matters at either end).
  * A 6-pin receptacle on either side would break 100 W: two receptacles need
    the CC pins tied (orientation), and tied CC + an e-marked cable puts the
    cable's Ra in parallel with the sink's Rd -> source sees no sink. That is
    exactly why Warden rev C (DECISION-019) is limited to plain 3 A cables.
  * Board-mount 6-pin USB-C PLUGS do not exist; 24-pin plugs are 0.5 mm pitch
    (not hand-solderable). Pigtails = big holes, hand-solderable.
  * THE E-MARKER HALF GOES ON J1A (charger side). Many cables carry a single
    e-marker in one plug; the charger can only power (VCONN) and read the one
    in the plug it is connected to. If the charger offers only 3 A / 60 W,
    swap the halves.

POWER PATH
  VBUS_IN -> RS1 10 mOhm (2512) -> VBUS_MID -> Q1 AO4407A (S=MID, D=OUT) -> VBUS_OUT
  * Shunt BEFORE the switch: INA219 bus voltage (measured at IN-) reads the
    negotiated input voltage even while the output is off; shunt current is
    load current only (the buck taps VBUS_IN ahead of the shunt).
  * Q1 gate: R1 10k G-S pull-up (off), Q2 AO3400 pulls the gate down via R2 1k.
    D1 12 V zener G-S clamps Vgs at 20 V input (AO4407A Vgs max +/-25 V).
      20 V in: Vgs clamped ~-12 V, R2 carries (20-12)/1k = 8 mA (64 mW).
       5 V in: Vgs = -5 * 10/11 = -4.5 V (Rds(on) < 17 mOhm at -6 V class).
  * Default state = ON (fail-on): R4 100k pulls Q2's gate to +3V3, so a dead or
    rebooting ESP leaves the device powered, like a plain cable. For fail-OFF,
    fit R5 (to GND) instead of R4. Fit exactly one.
  * Q1's body diode conducts OUT -> MID when off: power flows charger -> device
    only. Power-role swaps (laptops/phones/power banks) are not supported.
  * NO GND SWITCHING, ever: GND is the CC signalling reference.

MONITORING
  U2 INA219 (SOIC-8, 0x40: A0=A1=GND). 10 mOhm shunt, use PGA /2 (+/-80 mV ->
  8 A full scale); 5 A = 50 mV. VBUS_OUT / 11 (R6 100k : R7 10k) on XIAO A0
  confirms the switch actually opened/closed (21 V -> 1.91 V).

LOGIC POWER
  J3 = 4-pin header for a buck MODULE (IN+, IN-, OUT+, OUT-), fed from VBUS_IN.
  Planned: PartsBin [267] fixed-3.3 V buck module (MP2307 class, 4.75-23 V in;
  20 V PD is 21 V worst case, inside 23 V). Alternative: [269] MP1584EN
  ADJUSTABLE (<=28 V in), which must be SET to 3.3 V on its trimpot. Either
  way, MEASURE 3.3 V ON J3 BEFORE THE XIAO IS FITTED. Its +3V3 drives the XIAO 3V3 PIN; XIAO 5V pin is NOT
  connected. No unbranded module publishes a pad drawing, so it is flown on
  four short wires/legs to J3 (the Warden J9 lesson).

VERIFIED PINOUTS (do not "correct" from memory)
  * XIAO ESP32-C6 footprint copied from the Warden carrier (land-gated, 15.24 mm
    row spacing). Pin order, USB-C at top: left D0..D6, right 5V, GND, 3V3, D10..D7.
  * INA219 SOIC-8 (D): 1=A1 2=A0 3=SDA 4=SCL 5=VS 6=GND 7=IN- 8=IN+
    (TI SBOS448G pin table; pin 7 by elimination - check the figure at assembly).
  * AO4407A SOIC-8: 1,2,3=S 4=G 5-8=D (AOS datasheet). P-channel: SOURCE -> rail.
  * AO3400 SOT-23: 1=G 2=S 3=D.
  * Zener (KiCad Diode_THT): pad 1 = CATHODE (banded end) -> VBUS_MID.
"""
import json, os, re, uuid

os.chdir(os.path.dirname(os.path.abspath(__file__)))
GRID = 1.27
LIB = "usbsw"
PROJ = "usbc-switch"


def snap(v):
    return round(round(v / GRID) * GRID, 4)


def U():
    return str(uuid.uuid4())


SYMS = {}


def sym(name, ref, fp, pins, w=10.16, datasheet="", desc="", power=False):
    ys = [p[4] for p in pins]
    top, bot = max(ys) + 2.54, min(ys) - 2.54
    body = ""
    if not power:
        body = (f'      (rectangle (start {-w} {top}) (end {w} {bot})\n'
                '        (stroke (width 0.254) (type default))'
                ' (fill (type background)))')
    pl, coords = [], {}
    for num, pn, et, side, y in pins:
        x, rot = (-w - 2.54, 0) if side == "L" else (w + 2.54, 180)
        coords[num] = (x, y)
        pl.append(f'''      (pin {et} line (at {x} {y} {rot}) (length 2.54)
        (name "{pn}" (effects (font (size 1.27 1.27))))
        (number "{num}" (effects (font (size 1.27 1.27)))))''')
    SYMS[name] = coords
    pwr = '    (power)\n' if power else ''
    return f'''  (symbol "{name}"
{pwr}    (pin_names (offset 0.508)) (exclude_from_sim no) (in_bom {"no" if power else "yes"}) (on_board yes)
    (property "Reference" "{ref}" (at 0 {top + 2.54} 0)
      (effects (font (size 1.27 1.27))))
    (property "Value" "{name}" (at 0 {bot - 2.54} 0)
      (effects (font (size 1.27 1.27))))
    (property "Footprint" "{fp}" (at 0 0 0)
      (effects (font (size 1.27 1.27)) (hide yes)))
    (property "Datasheet" "{datasheet}" (at 0 0 0)
      (effects (font (size 1.27 1.27)) (hide yes)))
    (property "Description" "{desc}" (at 0 0 0)
      (effects (font (size 1.27 1.27)) (hide yes)))
    (symbol "{name}_0_1"
{body}
    )
    (symbol "{name}_1_1"
{chr(10).join(pl)}
    )
  )'''


FPS = {
    "XIAO_ESP32C6": f"{LIB}:XIAO_ESP32C6_THT",
    "USBC_Pigtail": f"{LIB}:USBC_Pigtail_Pads",
    "USB_C_Plug_V": f"{LIB}:USB_C_Plug_Vertical_JTJ_C168690",
    "USB_C_HRO_16P": "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12",
    "INA219_SOIC8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    "PMOS_SOIC8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
    "NMOS_SOT23": "Package_TO_SOT_SMD:SOT-23_Handsoldering",
    "R_Shunt": "Resistor_SMD:R_2512_6332Metric_Pad1.40x3.35mm_HandSolder",
    "R": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P2.54mm_Vertical",
    "C": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm",
    "CP": "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm",
    "D_Zener": "Diode_THT:D_DO-201AD_P5.08mm_Vertical_KathodeUp",
    "Conn_1x04": "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
    "SW_Push": "Button_Switch_THT:SW_PUSH_6mm",
    "SolderJumper_2": "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm",
    "PWR_FLAG": "",
}

out = []
out.append(sym("XIAO_ESP32C6", "U", FPS["XIAO_ESP32C6"], [
    ("1", "D0/A0/GPIO0", "bidirectional", "L", 7.62),
    ("2", "D1/GPIO1", "bidirectional", "L", 5.08),
    ("3", "D2/A2/GPIO2", "bidirectional", "L", 2.54),
    ("4", "D3/GPIO21", "bidirectional", "L", 0.0),
    ("5", "D4/GPIO22", "bidirectional", "L", -2.54),
    ("6", "D5/GPIO23", "bidirectional", "L", -5.08),
    ("7", "D6/TX/GPIO16", "bidirectional", "L", -7.62),
    ("14", "5V", "power_in", "R", 7.62),
    ("13", "GND", "power_in", "R", 5.08),
    ("12", "3V3", "power_in", "R", 2.54),
    ("11", "D10/GPIO18", "bidirectional", "R", 0.0),
    ("10", "D9/GPIO20", "bidirectional", "R", -2.54),
    ("9", "D8/GPIO19", "bidirectional", "R", -5.08),
    ("8", "D7/RX/GPIO17", "bidirectional", "R", -7.62)], 12.7,
    "https://wiki.seeedstudio.com/xiao_esp32c6_getting_started/",
    "Seeed XIAO ESP32-C6 on THT headers"))
out.append(sym("USBC_Pigtail", "J", FPS["USBC_Pigtail"], [
    ("1", "VBUS", "passive", "R", 5.08), ("2", "GND", "passive", "R", 2.54),
    ("3", "CC", "passive", "R", 0.0), ("4", "D+", "passive", "R", -2.54),
    ("5", "D-", "passive", "R", -5.08)], 7.62, "",
    "Solder pads for one half of a cut 100W/5A e-marked USB 2.0 C-C cable"))
# J1: Jing Tuo Jin 918-118A2021Y40000 vertical 24P plug (LCSC C168690, 3 A).
# Footprint = JLC/EasyEDA land pattern via easyeda2kicad; shell legs are pad "0".
out.append(sym("USB_C_Plug_V", "J", FPS["USB_C_Plug_V"], [
    ("A4", "VBUS", "passive", "R", 15.24), ("A9", "VBUS", "passive", "R", 12.7),
    ("B4", "VBUS", "passive", "R", 10.16), ("B9", "VBUS", "passive", "R", 7.62),
    ("A5", "CC", "passive", "R", 5.08), ("B5", "VCONN", "passive", "R", 2.54),
    ("A6", "D+", "passive", "R", 0.0), ("A7", "D-", "passive", "R", -2.54),
    ("B6", "D+(B)", "passive", "R", -5.08), ("B7", "D-(B)", "passive", "R", -7.62),
    ("A1", "GND", "passive", "R", -10.16), ("A12", "GND", "passive", "R", -12.7),
    ("B1", "GND", "passive", "R", -15.24), ("B12", "GND", "passive", "R", -17.78),
    ("0", "SHIELD", "passive", "R", -20.32),
    ("A2", "TX1+", "passive", "L", 15.24), ("A3", "TX1-", "passive", "L", 12.7),
    ("A8", "SBU1", "passive", "L", 10.16), ("A10", "RX2-", "passive", "L", 7.62),
    ("A11", "RX2+", "passive", "L", 5.08), ("B2", "TX2+", "passive", "L", 2.54),
    ("B3", "TX2-", "passive", "L", 0.0), ("B8", "SBU2", "passive", "L", -2.54),
    ("B10", "RX1-", "passive", "L", -5.08), ("B11", "RX1+", "passive", "L", -7.62)], 10.16,
    "https://www.lcsc.com/product-detail/C168690.html",
    "USB-C PLUG vertical 24P, Jing Tuo Jin 918-118A2021Y40000 (LCSC C168690), 3 A"))
out.append(sym("USB_C_HRO_16P", "J", FPS["USB_C_HRO_16P"], [
    ("A4", "VBUS", "passive", "R", 12.7), ("A9", "VBUS", "passive", "R", 10.16),
    ("B4", "VBUS", "passive", "R", 7.62), ("B9", "VBUS", "passive", "R", 5.08),
    ("A5", "CC1", "passive", "R", 2.54), ("B5", "CC2", "passive", "R", 0.0),
    ("A1", "GND", "passive", "R", -2.54), ("A12", "GND", "passive", "R", -5.08),
    ("B1", "GND", "passive", "R", -7.62), ("B12", "GND", "passive", "R", -10.16),
    ("S1", "SHIELD", "passive", "R", -12.7),
    ("A6", "D+", "passive", "L", 5.08), ("B6", "D+", "passive", "L", 2.54),
    ("A7", "D-", "passive", "L", 0.0), ("B7", "D-", "passive", "L", -2.54),
    ("A8", "SBU1", "passive", "L", -5.08), ("B8", "SBU2", "passive", "L", -7.62)], 7.62,
    "https://jlcpcb.com/partdetail/C165948",
    "USB-C receptacle HRO TYPE-C-31-M-12 (LCSC C165948), 16P, 5A 20V"))
out.append(sym("INA219_SOIC8", "U", FPS["INA219_SOIC8"], [
    ("8", "IN+", "input", "L", 5.08), ("7", "IN-", "input", "L", 2.54),
    ("5", "VS", "power_in", "L", -2.54), ("6", "GND", "power_in", "L", -5.08),
    ("3", "SDA", "bidirectional", "R", 5.08), ("4", "SCL", "input", "R", 2.54),
    ("2", "A0", "input", "R", -2.54), ("1", "A1", "input", "R", -5.08)], 7.62,
    "https://www.ti.com/lit/ds/symlink/ina219.pdf",
    "INA219AID current/power monitor, SOIC-8: 1=A1 2=A0 3=SDA 4=SCL 5=VS 6=GND 7=IN- 8=IN+"))
out.append(sym("PMOS_SOIC8", "Q", FPS["PMOS_SOIC8"], [
    ("1", "S", "passive", "L", 5.08), ("2", "S", "passive", "L", 2.54),
    ("3", "S", "passive", "L", 0.0), ("4", "G", "input", "L", -5.08),
    ("5", "D", "passive", "R", 5.08), ("6", "D", "passive", "R", 2.54),
    ("7", "D", "passive", "R", 0.0), ("8", "D", "passive", "R", -2.54)], 7.62,
    "https://www.aosmd.com/sites/default/files/res/datasheets/AO4407A.pdf",
    "AO4407A P-MOSFET -30V -12A, SOIC-8: 1-3=S 4=G 5-8=D"))
out.append(sym("NMOS_SOT23", "Q", FPS["NMOS_SOT23"], [
    ("1", "G", "input", "L", 0.0), ("3", "D", "passive", "R", 2.54),
    ("2", "S", "passive", "R", -2.54)], 5.08, "",
    "AO3400 N-MOSFET SOT-23: 1=G 2=S 3=D"))
out.append(sym("R_Shunt", "R", FPS["R_Shunt"],
               [("1", "1", "passive", "L", 0.0), ("2", "2", "passive", "R", 0.0)],
               5.08, "", "Current-sense resistor 10 mOhm 1% 2512"))
out.append(sym("R", "R", FPS["R"],
               [("1", "1", "passive", "L", 0.0), ("2", "2", "passive", "R", 0.0)],
               5.08, "", "Resistor"))
out.append(sym("C", "C", FPS["C"],
               [("1", "1", "passive", "L", 0.0), ("2", "2", "passive", "R", 0.0)],
               5.08, "", "Capacitor"))
out.append(sym("CP", "C", FPS["CP"],
               [("1", "+", "passive", "L", 0.0), ("2", "-", "passive", "R", 0.0)],
               5.08, "", "Polarized capacitor"))
# KiCad Diode_THT convention: pad 1 = cathode (banded end), pad 2 = anode.
out.append(sym("D_Zener", "D", FPS["D_Zener"],
               [("2", "A", "passive", "L", 0.0), ("1", "K", "passive", "R", 0.0)],
               5.08, "", "Zener diode 1N5349B 12V 5W (DO-201AD), pad 1 = cathode"))
out.append(sym("Conn_1x04", "J", FPS["Conn_1x04"],
               [("1", "1", "passive", "L", 3.81), ("2", "2", "passive", "L", 1.27),
                ("3", "3", "passive", "L", -1.27), ("4", "4", "passive", "L", -3.81)],
               6.35, "", "4-pin header"))
out.append(sym("SW_Push", "SW", FPS["SW_Push"],
               [("1", "1", "passive", "L", 0.0), ("2", "2", "passive", "R", 0.0)],
               5.08, "", "6x6 mm tactile push button"))
out.append(sym("SolderJumper_2", "JP", FPS["SolderJumper_2"],
               [("1", "1", "passive", "L", 0.0), ("2", "2", "passive", "R", 0.0)],
               5.08, "", "Solder jumper, 2 pads, open by default"))
out.append(sym("PWR_FLAG", "#FLG", "", [("1", "pwr", "power_out", "L", 0.0)],
               2.54, "", "Power flag", power=True))

open(f"{LIB}.kicad_sym", "w").write(
    '(kicad_symbol_lib (version 20241209) (generator "empire12-gen")'
    ' (generator_version "9.0")\n' + "\n".join(out) + "\n)\n")

ROOT = U()
items, refs = [], {}


def place(lib, ref, val, at, conns, nc=(), dnp=False):
    px, py = snap(at[0]), snap(at[1])
    coords = SYMS[lib]
    ys = [c[1] for c in coords.values()]
    r_off, v_off = snap(max(ys) + 5.08), snap(abs(min(ys)) + 5.08)
    fp = FPS.get(lib, "")
    items.append(f'''  (symbol (lib_id "{LIB}:{lib}") (at {px} {py} 0) (unit 1)
    (exclude_from_sim no) (in_bom {"no" if ref.startswith("#") else "yes"})
    (on_board yes) (dnp {"yes" if dnp else "no"}) (uuid "{U()}")
    (property "Reference" "{ref}" (at {px} {snap(py - r_off)} 0)
      (effects (font (size 1.27 1.27))))
    (property "Value" "{val}" (at {px} {snap(py + v_off)} 0)
      (effects (font (size 1.27 1.27))))
    (property "Footprint" "{fp}" (at {px} {py} 0)
      (effects (font (size 1.27 1.27)) (hide yes)))
{"".join(f'    (pin "{n}" (uuid "{U()}"))' + chr(10) for n in coords)}    (instances (project "{PROJ}"
      (path "/{ROOT}" (reference "{ref}") (unit 1))))
  )''')
    for num, net in conns.items():
        cx, cy = coords[num]
        ax, ay = snap(px + cx), snap(py - cy)
        d = -2.54 if cx < 0 else 2.54
        ex = snap(ax + d)
        items.append(f'  (wire (pts (xy {ax} {ay}) (xy {ex} {ay}))'
                     f' (stroke (width 0) (type default)) (uuid "{U()}"))')
        just, rot = ("right", 180) if d < 0 else ("left", 0)
        items.append(f'''  (label "{net}" (at {ex} {ay} {rot})
    (effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid "{U()}"))''')
    for num in nc:
        cx, cy = coords[num]
        items.append(f'  (no_connect (at {snap(px + cx)} {snap(py - cy)})'
                     f' (uuid "{U()}"))')
    if not ref.startswith("#"):
        refs[ref] = val + (" [DNP]" if dnp else "")


# --- 60 W: JLC-placed plug J1 -> socket J2; CC1/CC2/D+/D- straight through ---
place("USB_C_Plug_V", "J1", "PLUG vertical 3A (C168690)", (30.48, 68.58),
      {"A4": "VBUS_IN", "A9": "VBUS_IN", "B4": "VBUS_IN", "B9": "VBUS_IN",
       "A5": "CC1", "B5": "CC2", "A6": "D+", "A7": "D-",
       "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "0": "GND"},
      # B6/B7: a PLUG carries only one D+/D- pair (A6/A7); the mating
      # receptacle ties A6/B6 and A7/B7 itself. Leaving them NC also saves two
      # 0.5 mm-pitch escapes under the plug.
      nc=("A2", "A3", "A8", "A10", "A11", "B2", "B3", "B6", "B7", "B8",
          "B10", "B11"))
place("USB_C_HRO_16P", "J2", "SOCKET (C165948)", (238.76, 68.58),
      {"A4": "VBUS_OUT", "A9": "VBUS_OUT", "B4": "VBUS_OUT", "B9": "VBUS_OUT",
       "A5": "CC1", "B5": "CC2", "A6": "D+", "B6": "D+", "A7": "D-", "B7": "D-",
       "A1": "GND", "A12": "GND", "B1": "GND", "B12": "GND", "S1": "GND"},
      nc=("A8", "B8"))
# --- 100 W mod: cut-cable pigtail pads on the same nets (J1/J2 then DNP) ---
place("USBC_Pigtail", "J1A", "100W MOD IN: e-marker half", (30.48, 22.86),
      {"1": "VBUS_IN", "2": "GND", "3": "CC1", "4": "D+", "5": "D-"}, dnp=True)
place("USBC_Pigtail", "J2A", "100W MOD OUT: device half", (238.76, 22.86),
      {"1": "VBUS_OUT", "2": "GND", "3": "CC1", "4": "D+", "5": "D-"}, dnp=True)
place("PWR_FLAG", "#FLG1", "PWR_FLAG", (66.04, 22.86), {"1": "VBUS_IN"})
place("PWR_FLAG", "#FLG2", "PWR_FLAG", (91.44, 22.86), {"1": "GND"})

# --- power path: shunt -> P-FET ---
place("R_Shunt", "RS1", "10mR 1% 2512", (76.2, 45.72), {"1": "VBUS_IN", "2": "VBUS_MID"})
place("PMOS_SOIC8", "Q1", "AO4407A", (139.7, 50.8),
      {"1": "VBUS_MID", "2": "VBUS_MID", "3": "VBUS_MID", "4": "Q1_GATE",
       "5": "VBUS_OUT", "6": "VBUS_OUT", "7": "VBUS_OUT", "8": "VBUS_OUT"})
place("R", "R1", "10k", (139.7, 86.36), {"1": "VBUS_MID", "2": "Q1_GATE"})
place("D_Zener", "D1", "1N5349B 12V", (139.7, 99.06), {"1": "VBUS_MID", "2": "Q1_GATE"})
place("R", "R2", "1k", (139.7, 111.76), {"1": "Q1_GATE", "2": "Q2_DRAIN"})
place("NMOS_SOT23", "Q2", "AO3400", (139.7, 129.54),
      {"1": "Q2_G", "3": "Q2_DRAIN", "2": "GND"})
place("R", "R3", "100R", (101.6, 129.54), {"1": "SW_CTRL", "2": "Q2_G"})
place("R", "R4", "100k (fail-ON)", (101.6, 142.24), {"1": "+3V3", "2": "Q2_G"})
place("R", "R5", "100k (fail-OFF alt)", (101.6, 154.94), {"1": "Q2_G", "2": "GND"}, dnp=True)

# --- output sense divider: VBUS_OUT/11 -> A0 ---
place("R", "R6", "100k", (190.5, 86.36), {"1": "VBUS_OUT", "2": "VOUT_SENSE"})
place("R", "R7", "10k", (190.5, 99.06), {"1": "VOUT_SENSE", "2": "GND"})

# --- current / power monitor ---
place("INA219_SOIC8", "U2", "INA219AID", (76.2, 99.06),
      {"8": "VBUS_IN", "7": "VBUS_MID", "5": "+3V3", "6": "GND",
       "3": "SDA", "4": "SCL", "2": "GND", "1": "GND"})
place("C", "C1", "100nF", (76.2, 124.46), {"1": "+3V3", "2": "GND"})
place("R", "R8", "4.7k", (50.8, 142.24), {"1": "+3V3", "2": "SDA"})
place("R", "R9", "4.7k", (50.8, 154.94), {"1": "+3V3", "2": "SCL"})

# --- logic power: buck module on J3, set to 3.3 V ---
place("Conn_1x04", "J3", "BUCK MODULE 3.3V", (30.48, 99.06),
      {"1": "VBUS_IN", "2": "GND", "3": "+3V3", "4": "GND"})
place("PWR_FLAG", "#FLG3", "PWR_FLAG", (30.48, 124.46), {"1": "+3V3"})
place("CP", "C2", "10uF 25V", (30.48, 139.7), {"1": "+3V3", "2": "GND"})

# --- MCU ---
place("XIAO_ESP32C6", "U1", "XIAO_ESP32C6", (238.76, 129.54),
      {"13": "GND", "12": "+3V3",
       "1": "VOUT_SENSE", "2": "SW_CTRL", "3": "BTN", "4": "MODE_100W",
       # I2C is SWAPPED vs the XIAO's default labels (SCL on D4, SDA on
       # D5) so the two lines reach the XIAO without crossing on the PCB;
       # ESPHome takes any GPIO (firmware: sda GPIO23, scl GPIO22).
       "5": "SCL", "6": "SDA"},
      # 5V (pin 14) deliberately unconnected: powered on its 3V3 pin from J3.
      nc=("14", "7", "8", "9", "10", "11"))
place("SW_Push", "SW1", "LOCAL TOGGLE", (190.5, 154.94), {"1": "BTN", "2": "GND"})
# JP1 = BUILD-MODE flag for the firmware, NOT a power-path selector. Only one
# connector set is ever fitted (J1/J2 by JLC, or J1A/J2A pigtails), so there
# is nothing to switch; a jumper in a 5 A VBUS path would only add loss.
# Open (internal pull-up) = 60 W build -> trip ~3.2 A. Bridged = 100 W -> ~5.2 A.
place("SolderJumper_2", "JP1", "MODE: bridge = 100W", (190.5, 167.64),
      {"1": "MODE_100W", "2": "GND"})

TXT = []


def note(t, x, y, size=2.0):
    TXT.append(f'  (text "{t}" (at {snap(x)} {snap(y)} 0)'
               f' (effects (font (size {size} {size})) (justify left bottom))'
               f' (uuid "{U()}"))')


note("USB-C Inline Power Switch + Monitor (rev A, 2026-12-02) - 60 W plug/socket, 100 W pigtail mod", 20, 12.7, 3.0)
NX, NY = 280.0, 44.45
for i, line in enumerate([
        "60 W BUILD: JLC places ONLY J1 (vertical plug, 3 A) and J2",
        "(socket), TOP side. Everything else hand-soldered on BOTTOM.",
        "Firmware trips output > ~3.2 A (J1 is a 3 A part).",
        "100 W MOD: J1/J2 NOT fitted; cut 100W/5A e-marked cable halves",
        "on J1A/J2A, E-MARKER HALF ON J1A. Wires by CONTINUITY.",
        "CC1/CC2, D+, D- pass straight through. Only VBUS is switched.",
        "GND is NEVER switched (it is the CC signalling reference).",
        "",
        "Q1 = P-FET: SOURCE pins 1-3 -> VBUS_MID (rail side).",
        "D1 12V zener clamps Vgs; pad 1 (band) = cathode -> VBUS_MID.",
        "",
        "R4 = fail-ON (default). R5 = fail-OFF. FIT EXACTLY ONE.",
        "",
        "J3 BUCK: fixed 3.3V module [267] (or adjustable [269] SET to",
        "3.3V). MEASURE 3.3V on J3 BEFORE the XIAO is plugged in.",
        "20V on the XIAO 3V3 pin destroys it.",
        "XIAO 5V pin NOT connected. Flash the XIAO with the board",
        "UNPOWERED (its own LDO would parallel the buck).",
        "",
        "INA219 0x40, shunt 10 mOhm, PGA /2 (80 mV = 8 A FS).",
        "VOUT_SENSE = VBUS_OUT/11 on A0 (switch-state check).",
        "SW1 on D2 = local toggle (internal pull-up).",
        "JP1 on D3 = BUILD MODE (fw reads it, pull-up): OPEN = 60 W,",
        "trip ~3.2 A. BRIDGED = 100 W pigtail mod, trip ~5.2 A.",
        "JP1 does NOT route power - only one connector set is fitted.",
]):
    if line:
        note(line, NX, NY + i * 6.35)

sch = f'''(kicad_sch (version 20250114) (generator "empire12-gen") (generator_version "9.0")
  (uuid "{ROOT}")
  (paper "A3")
  (title_block (title "USB-C Inline Power Switch + Monitor") (date "2026-12-02")
    (rev "A") (company "Empire12"))
  (lib_symbols)
{chr(10).join(items)}
{chr(10).join(TXT)}
  (sheet_instances (path "/" (page "1")))
)
'''

lib = open(f"{LIB}.kicad_sym").read()
blocks, i = [], 0
while True:
    m = re.search(r'\n  \(symbol "([^"]+)"', lib[i:])
    if not m:
        break
    start, name = i + m.start() + 1, m.group(1)
    d, j = 0, start
    while True:
        if lib[j] == '(':
            d += 1
        elif lib[j] == ')':
            d -= 1
            if d == 0:
                break
        j += 1
    blocks.append(lib[start:j + 1].replace(
        f'(symbol "{name}"', f'(symbol "{LIB}:{name}"', 1))
    i = j + 1
sch = sch.replace("  (lib_symbols)", "  (lib_symbols\n" + "\n".join(blocks) + "\n  )")
open(f"{PROJ}.kicad_sch", "w").write(sch)

open("sym-lib-table", "w").write(
    f'(sym_lib_table\n  (version 7)\n  (lib (name "{LIB}")(type "KiCad")'
    f'(uri "${{KIPRJMOD}}/{LIB}.kicad_sym")(options "")(descr "USB switch symbols"))\n)\n')
open("fp-lib-table", "w").write(
    f'(fp_lib_table\n  (version 7)\n  (lib (name "{LIB}")(type "KiCad")'
    f'(uri "${{KIPRJMOD}}/lib.pretty")(options "")(descr "USB switch footprints"))\n)\n')
open(f"{PROJ}.kicad_pro", "w").write(json.dumps({
    "board": {"design_settings": {}},
    "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
    "meta": {"filename": f"{PROJ}.kicad_pro", "version": 3},
    "sheets": [[ROOT, "Root"]]}, indent=2) + "\n")

print(f"symbols: {len(out)}   components: {len(refs)}")
for r, v in sorted(refs.items()):
    print(f"  {r:5} {v}")
