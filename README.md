# USB-C Inline Power Switch + Monitor

An inline USB-C power switch for Home Assistant: turns a USB-C-powered device
on and off and reports volts, amps and watts. It passes up to **100 W (20 V / 5 A)**.

- **Form:** the two halves of one cut 100 W / 5 A e-marked USB 2.0 C-to-C cable
  soldered to a small board. Electrically the finished unit *is* that cable, with
  a switch in VBUS: one CC wire end to end, the e-marker still in a plug, and
  plugs at both ends, so orientation never matters.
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
  lib.pretty/         XIAO THT footprint (Warden, land-gated) + pigtail pads
```

## Status

Rev A **schematic only** (ERC 0/0). PCB layout, routing and the fab package are
not started. **Do not order.**

## Build rules (also on the silk and in PartsBin)

1. Identify the cut cable's wires by **continuity**, not colour.
2. **The e-marker half goes on J1 (charger side).** If the charger offers only
   60 W, swap the halves.
3. Set the buck module to **3.3 V** before the XIAO is plugged in.
4. Flash the XIAO with the board **unpowered**.
5. Fit exactly one of R4 (fail-ON) / R5 (fail-OFF).
