<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="images/logo-dark.png">
    <img src="images/logo.png" alt="Filament Tracker" width="420">
  </picture>
</p>

<p align="center"><i>Filament usage of your 3D printer, spool by spool, inside Home Assistant</i></p>

<p align="center">
  <a href="https://github.com/ivhazu/ha-filament-tracker/releases"><img alt="Release" src="https://img.shields.io/github/v/release/ivhazu/ha-filament-tracker?style=flat-square"></a>
  <a href="LICENSE"><img alt="License" src="https://img.shields.io/github/license/ivhazu/ha-filament-tracker?style=flat-square"></a>
  <img alt="Home Assistant" src="https://img.shields.io/badge/Home%20Assistant-2025.11%2B-41BDF5?style=flat-square&logo=homeassistant&logoColor=white">
  <a href="https://github.com/ivhazu/ha-filament-tracker/actions/workflows/validate.yml"><img alt="Validate" src="https://img.shields.io/github/actions/workflow/status/ivhazu/ha-filament-tracker/validate.yml?branch=main&label=validate&style=flat-square"></a>
  <a href="https://github.com/ivhazu/ha-filament-tracker/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/ivhazu/ha-filament-tracker/tests.yml?branch=main&label=tests&style=flat-square"></a>
</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=ivhazu&repository=ha-filament-tracker&category=integration"><img alt="Add to Marketplace" src="https://img.shields.io/badge/Add%20to-Marketplace-41BDF5?style=for-the-badge&logo=homeassistant&logoColor=white"></a>
</p>

<p align="center"><a href="README_IT.md">🇮🇹 Leggi in italiano</a></p>

Filament Tracker reads the "used material" sensor your printer already has in Home Assistant and subtracts it from the spool you loaded. No Spoolman, no extra server, no cloud. It is made for printers that use **one spool at a time**.

### What you need

A sensor with the length of filament used, in any unit of length (mm, cm, m...). Developed with a Creality Ender-3 V3 KE and [ha_creality_ws](https://github.com/3dg1luk43/ha_creality_ws), whose sensors are suggested automatically, but not tied to it. Two kinds of sensor are supported:

- **per print**: goes back to zero at every print;
- **cumulative**: always grows.

The print status sensor is optional: it tells when a print ends.

### Installation

1. Click **Add to Marketplace** above, or open **Settings → Marketplace**, use **Add from link** and paste `https://github.com/ivhazu/ha-filament-tracker` (category **Integration**).
2. Download **Filament Tracker** and restart Home Assistant if it asks you to.
3. *Settings → Devices & services → Add integration → Filament Tracker*, with the printer on.
4. On the integration page, *Add spool* for each spool. For one already in use, fill in the quantity left now.
5. Choose the **Loaded spool** of the printer. Without one, usage is not subtracted from any spool.

Requirements: Home Assistant **2025.11** or later. On versions before 2026.11, use HACS the same way (custom repository).

### Entities

| Device | Entity | |
|---|---|---|
| Printer | Loaded spool | Change it when you change the spool, even during a print |
| Printer | Last print length / weight | With end time and spool as attributes |
| Spool | Used length | m |
| Spool | Remaining length / weight / percentage | m, g, % |
| Spool | Low filament | On at or below the threshold |
| Spool | New spool | Button: same spool, full again |
| Spool | Correct remaining weight | Type the grams left, for example after weighing it |

While printing, values are refreshed about once a minute, and at the end of the print.

### Actions and event

- `filament_tracker.add_usage`: subtracts filament used elsewhere (`device_id` of the spool, with `length` in m or `weight` in g).
- `filament_tracker.set_remaining`: sets what is left (same fields).
- Event `filament_tracker_low_filament`: fired once when a spool reaches its threshold, with `device_id`, `printer`, `spool`, `material`, `remaining_m`, `remaining_g` and `remaining_percent`.

### Examples

Entity IDs depend on your names and language: check yours.

```yaml
type: entities
title: Filament
entities:
  - entity: select.ender3v3ke_loaded_spool
  - entity: sensor.black_pla_remaining_weight
  - entity: sensor.black_pla_remaining_length
  - entity: sensor.ender3v3ke_last_print_weight
  - entity: button.black_pla_new_spool
```

```yaml
type: gauge
entity: sensor.black_pla_remaining
name: Black PLA
needle: true
segments:
  - from: 0
    color: var(--error-color)
  - from: 10
    color: var(--warning-color)
  - from: 25
    color: var(--success-color)
```

Notification when a spool is running out:

```yaml
triggers:
  - trigger: event
    event_type: filament_tracker_low_filament
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_phone
    data:
      message: >-
        {{ trigger.event.data.spool }}: {{ trigger.event.data.remaining_g }} g
        ({{ trigger.event.data.remaining_m }} m) left.
```

The sensor of the printer can write hundreds of rows per print to the database. Filament Tracker does not need its history, so you can exclude it (restart Home Assistant afterwards):

```yaml
recorder:
  exclude:
    entities:
      - sensor.ender3v3ke_used_material_length
```

### How it counts

Only the increase from the last value seen is counted, and that value is saved with the spools. So:

- stopped and failed prints count too;
- if the printer is switched off before its counter goes back to zero, nothing is lost;
- if Home Assistant restarts during a print, the filament used meanwhile is counted, once. If a *different* print started in the meantime, part of it may be missed;
- the value found at the first setup is a starting point, not usage.

Weight = length × section × density. Default densities (g/cm³): PLA 1.24, PETG 1.27, ABS 1.04, ASA 1.07, TPU 1.21. One kilogram of 1.75 mm PLA is about 335 m.

### License

[MIT](LICENSE)
