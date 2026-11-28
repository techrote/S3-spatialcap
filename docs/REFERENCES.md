# Technical reference register

Primary references (reviewed 2026-11-28; pin version or commit in each implementation):
- [ESP32-S3 hardware schematic checklist: touch GPIOs, shield and series resistance](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/schematic-checklist.html)
- [ESP32-S3 PCB layout and proximity/shield guidance](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html)
- [ESP-IDF v5.5 ESP32-S3 capacitive touch driver](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/api-reference/peripherals/cap_touch_sens.html)
- [ESP-IDF v5.5 peripheral migration guide](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32s3/migration-guides/release-5.x/5.5/peripherals.html)
- [Espressif proximity sensing component](https://docs.espressif.com/projects/esp-iot-solution/en/latest/touch/touch_proximity_sensor.html)
- [Espressif ESP32-S3 technical documentation](https://www.espressif.com/en/products/socs/esp32-s3/resources)

Comparative research direction: Microchip GestIC/MGC3130 is an active transmitted-field architecture, not a native ESP32-S3 self-capacitance benchmark. Obtain primary datasheets and verify configuration before any comparative numerical claims. Classical theremin RF oscillators are another independent architecture.

Adjacent project repositories: see README. Their existence does not establish compatibility or physical performance.

Evidence tiers: vendor-documented silicon/API capability; engineering hypothesis; synthetic result; host replay; hosted build; physical measurements. Record which tier supports each claim and date/source/configuration. Current range, spatial accuracy and end-to-end latency remain unmeasured.
