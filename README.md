# USB-C Inline Power Switch + Monitor

An inline USB-C power switch for Home Assistant: turns a USB-C-powered device
on and off and reports volts, amps and watts.

- **60 W build (default):** a flat "puck" that plugs straight into the charger.
  J1 is a vertical USB-C plug (LCSC C168690, 3 A) and J2 is a USB-C socket
  (HRO TYPE-C-31-M-12, C165948) exiting sideways. **JLC places only these two
  parts** (top side, single-sided Economic PCBA). Everything else is
  hand-soldered on the bottom. The firmware trips the output above ~3.2 A.
- **100 W mod:** order the board without J1/J2 and solder the two halves of one
  cut 100 W / 5 A e-marked USB 2.0 C-to-C cable to the J1A/J2A pads (e-marker
  half on J1A).
- **Switch:** high-side P-MOSFET (AO4407A) with a 12 V zener gate clamp, driven by
  an AO3400. Fail-ON by default (R4); fail-OFF option (R5).
- **Monitor:** INA219 + 10 mΩ shunt (I²C 0x40), plus a VBUS_OUT divider that
  confirms the switch state.
- **Brains:** XIAO ESP32-C6 running ESPHome, powered on its 3V3 pin from a buck
  module (set to 3.3 V) on VBUS_IN. SW1 is a local toggle button.
- **Assembly:** everything is hand-solderable: THT passives, SOIC-8, SOT-23 and a 2512 shunt.

## Layout

```
hardware/usbc-switch/
  gen.py              generates symbols + schematic (regenerate, never hand-edit)
  usbc-switch.kicad_sch
  schematic.txt       text schematic (kicad_text_schematic.py + hand notes)
  usbc-switch-schematic.pdf
  lib.pretty/         XIAO THT footprint (Warden, land-gated), pigtail pads,
                      J1 plug footprint (JLC/EasyEDA C168690 via easyeda2kicad)
  gen_pcb.py          places parts, pours, pre-routes (pcbnew API) -> usbc-switch.kicad_pcb
  route.sh            gen -> fill -> freerouting (multi-pass) -> GND stitch -> DRC gate
                        router_input.py  keepouts over the power pours (router-only copy)
                        specctra.py      DSN export / SES import via pcbnew
                        stitch.py        GND stitching vias; fill_zones.py refills
  usbc-switch-routed.kicad_pcb   the routed board (DRC 0 errors, 0 unconnected)
  make_fab.sh         DRC gate -> gerbers/drill zip + JLC BOM/CPL (J1, J2) + previews
  fab/                rev A package: gerbers zip, BOM, CPL, preview.png
firmware/
  usbc-switch.yaml    ESPHome (INA219, output switch, overcurrent trip, JP1 mode)
```

## Status

Rev A **routed, not yet ordered or bench-tested.** 50 x 51 mm, 2-layer, 1 oz.
ERC 0/0; DRC 0 errors / 0 unconnected (silk overlap warnings only). The fab
package is in `hardware/usbc-switch/fab/`.

Before ordering:
- In JLC's placement preview, **check the rotation of J1 and J2**. KiCad and JLC
  don't always agree on connector zero orientation.
- Still to confirm on the bench: inrush when switching 20 V into a laptop; INA219
  SOIC pin 7 = IN-; the Mini360 buck holding at 21 V input.

Notes:
- The XIAO sits on sockets, rotated 180°, with its USB-C port facing the board
  centre. To flash over USB, pull it out (or flash OTA once ESPHome is running).
- I²C is **swapped** relative to the XIAO's labels so the two lines don't cross:
  SCL is on D4 (GPIO22) and SDA on D5 (GPIO23). The firmware matches.
- J1 is a plug, so it carries only one D+/D- pair (A6/A7). B6/B7 are NC.
- Tiny signal traces (CC/D±) are 0.127 mm with 0.13 mm clearance, which is inside
  JLC's 2-layer standard capability.

## Build rules (also on the silk and in PartsBin)

1. 60 W units: J1/J2 come placed by JLC; hand parts go on the **bottom** side.
2. 100 W units: identify the cut cable's wires by **continuity**, not colour.
   **The e-marker half goes on J1A (charger side).** If the charger offers only
   60 W, swap the halves.
3. Set the buck module to **3.3 V** before the XIAO is plugged in.
4. Flash the XIAO with the board **unpowered** (pull it from its sockets for USB).
5. Fit exactly one of R4 (fail-ON) / R5 (fail-OFF).
6. **JP1 = build mode** (read by the firmware): leave it OPEN on 60 W units
   (trip ~3.2 A); BRIDGE it on 100 W pigtail units (trip ~5.2 A). It routes no power.
