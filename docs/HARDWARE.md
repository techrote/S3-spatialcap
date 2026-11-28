# Native sensing and electrode experiments

## Electrical baseline
ESP32-S3 native touch channels TOUCH1–14 map to GPIO1–14. GPIO14 alone can drive the peripheral's shield; using it for that purpose removes it from the ordinary sensing allocation. Verify actual board pinout and board-attached circuitry; GPIO3 is a strap pin, so exclude it from first builds. Avoid native USB GPIO19/20 for unrelated connections when USB is in use. GPIO4–10 is a provisional seven-channel mapping, not a statement of accessibility on every board.

Wire one separate electrode to each configured touch GPIO through a nominal 510-ohm resistor near the chip (Espressif recommends 470 ohms–2 kohms). Keep wires short, separate them from digital/radio traces, and record actual wire lengths and routing. Use mechanically secured insulating covers. This resistor is not comprehensive ESD protection. No direct connections to external voltage sources, mains earth or driven active circuitry without an engineered interface; use approved power supplies and do not defeat protective earthing. For shield experiments follow the vendor layout/driver guidance, and compare shield disabled, passive grounded shielding (board GND only), and vendor-supported driven shielding separately. Shield shape/spacing and parasitic load can reduce rather than improve range. Do not drive arbitrary large plates directly without checking vendor constraints. Espressif notes a conducted susceptibility qualification limitation for the touch peripheral.

## Geometries (experimental, not validated)
| ID | Geometry | Proposed starting dimensions |
| --- | --- | --- |
| FIELD-1 | Independent pad, disc, foil or insulated rod | compare 10–15, 30, 50 and 80 mm discs; single size per run |
| FIELD-7 | Centre disc + six surrounding discs | 30–50 mm disc diameter; 70 mm ring radius |
| FIELD-3D | Four corner upright rods plus base electrodes | 150 x 150 mm frame, 100 mm rod height, short insulated leads; vary |
| FIELD-DUAL | Two five-pad arrays (four corners + centre) | adjustable spacing 150–350 mm between centres |
| FIELD-13 | 4 x 3 planar grid + optional reference electrode | 35 mm pads, 55–80 mm pitch; GPIO14 reserved for optional shield |

A 13-channel shielded array is a silicon-level maximum excluding GPIO14. On typical boards, avoid GPIO3 and use at most 12 channels with a shield until safe access to all remaining channels is confirmed. A reference electrode is still a sensor and is not intrinsically immune to hand signals. Configurable geometry files are experimental fixtures, not a PCB design. Consider reconfigurable cardboard/acrylic templates and copper/aluminium foil; test insulating film thickness, electrode shape, orientation and pitch independently.

## Initial wiring (FIELD-7)
| GPIO | Electrode |
| --- | --- |
| 4 | E0 centre |
| 5 | E1 east |
| 6 | E2 north-east |
| 7 | E3 north-west |
| 8 | E4 west |
| 9 | E5 south-west |
| 10 | E6 south-east |

Each line: GPIO -> series resistor -> short conductor -> insulated electrode. No electrode connected to another. Secure board and cables so movement is not mistaken for a hand. Use a nonconductive stand and measured reference grid. For ground sensitivity compare laptop USB, approved USB power and isolated battery operation; log host connection, body proximity, table material, cable motion, radio state and ambient conditions. Do not connect a grounded programmer to an isolated battery experiment unnoticed.

## Experimental controls
Run idle and deliberate contact controls, single-channel versus array, scanning order, adjacent channel interactions, shield alternatives, different electrode areas and cable lengths, Wi-Fi off/on and USB activity. Repeat power/ground arrangements, different hand sizes/orientations, and stationary/approaching/receding trajectories. Use a nonconductive jig and repeatable conductive phantom as a separate comparative fixture; document its electrical boundary conditions, not assumed equivalent to a person. Never connect test participants to mains or use protective earth as a sensing electrode.

No guaranteed free-air range, height resolution, touch safety certification or EMI compliance is claimed.
