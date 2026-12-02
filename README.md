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
```

## Status

Rev A **schematic only** (ERC 0/0). PCB layout, routing and the fab package are
not started. **Do not order.**

## Build rules (also on the silk and in PartsBin)

1. 60 W units: J1/J2 come placed by JLC; hand parts go on the **bottom** side.
2. 100 W units: identify the cut cable's wires by **continuity**, not colour.
   **The e-marker half goes on J1A (charger side).** If the charger offers only
   60 W, swap the halves.
3. Set the buck module to **3.3 V** before the XIAO is plugged in.
4. Flash the XIAO with the board **unpowered**.
5. Fit exactly one of R4 (fail-ON) / R5 (fail-OFF).
6. **JP1 = build mode** (read by the firmware): leave it OPEN on 60 W units
   (trip ~3.2 A); BRIDGE it on 100 W pigtail units (trip ~5.2 A). It routes no power.
