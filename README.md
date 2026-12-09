# ISG Portal

> **Private project – no support.** This is a personal integration written for one specific
> installation (Tecalor THZ 403 SOL). It is published as is, under the MIT license, for anyone who
> wants to read or reuse the code. There is no support of any kind: no help with installation or
> configuration, no bug fixes on request, no feature requests. Issues and pull requests are
> disabled. Use it at your own risk.
>
> This project is not affiliated with, endorsed by or connected to Tecalor or Stiebel Eltron.
> Product names are used only to describe compatibility.

Read-only Home Assistant custom integration for the web portal ("Servicewelt") of the
Tecalor / Stiebel Eltron Internet Service Gateway (ISG web).

It provides values that the ISG Modbus interface does not expose and is meant to run
alongside the Modbus integration [`pail23/stiebel_eltron_isg`](https://github.com/pail23/stiebel_eltron_isg):

- system status from *Diagnose → Status*, e.g. **defrost of the ventilation heat exchanger
  (ABTAUEN LL-WT)**, and the operating status as a cross-check
- evaporator and condenser temperature, exhaust air fan speed and target
- **Wh-resolution totals** of heat and electricity for the energy dashboard (the Modbus
  counters have whole kWh only)
- heating stage, energy management status, controller and ISG versions, CAN status
- the basic settings (heating curve, hystereses, integral part, hot water, ventilation,
  heat exchanger defrost, SG Ready, …) as diagnostic sensors

Status: under development. Tested only with a Tecalor THZ 403 SOL (controller software 439,
ISG web 12.6.6.0) and Home Assistant 2026.2 (tests) / 2026.11.

## Read-only

The integration never changes anything on the ISG or the heat pump. Apart from the login form
it only sends GET requests; it never submits a settings form (this is covered by a test).

## Installation

Either add `https://github.com/frankkopp/ha-isg-portal` as a custom repository (type
Integration) in the Marketplace and install *ISG Portal*, or copy `custom_components/isg_portal`
into the `custom_components` folder of your Home Assistant configuration. Restart Home Assistant
afterwards.

## Configuration

*Settings → Devices & services → Add integration → ISG Portal*

| Field | Description |
|---|---|
| Host | IP address or host name of the ISG, e.g. `192.168.1.77` |
| Username / Password | The login of the web portal |

The login is tested before the entry is created. The ISG is identified by its MAC address, so
the same ISG cannot be added twice, and a new IP address can be set with *Reconfigure*. If the
portal rejects the stored login, Home Assistant asks for new credentials (re-authentication).

Options: polling interval for live values (default 60 s) and for settings (default 3600 s).

## Data updates

- Live values: pages *Diagnose → Status*, *Info → Anlage* and *Info → Wärmepumpe*, every 60 s.
- Settings: the version page and the settings pages, every hour. After the first refresh only
  settings pages with at least one enabled entity are read.
- Pages are fetched one after another over a single session; the ISG is a small device.

## Entities

Entity IDs are always English and start with `isg_portal_` (e.g.
`sensor.isg_portal_evaporator_temperature`), independent of the Home Assistant language.
Names are translated (English, German). Settings are diagnostic entities; values that the Modbus
integration already provides, and solar settings, are disabled by default.

### Energy counters

The ISG keeps today's energy in a day register (Wh resolution) and the history in a sum register
(whole kWh). At midnight only whole kWh move to the sum; the fractional rest stays in the day
register. Therefore:

- There are no `*_today` sensors: after midnight the day register still holds the rest of the
  previous day (up to 0.999 kWh), so it is not a daily value. For daily, monthly or yearly
  values create a utility meter helper on the matching `*_total` sensor.
- `*_total` sensors (sum + day) have Wh resolution and `total_increasing`. They never go down and
  accept a jump of more than 2 kWh only when the next reading confirms it, so a page read between
  the two register updates at midnight cannot corrupt the statistics.

## Known limitations

- Labels on info and status pages are read in German; the portal language must be DEUTSCH.
- Entries of the system/operating status other than the known ones only appear in the
  `system_status` / `operating_status` sensors (attribute `entries`).
- Second heating circuit, time programs, error list and the expert menu are not read.

## Removal

*Settings → Devices & services → ISG Portal → ⋮ → Delete*, then remove
`custom_components/isg_portal` and restart Home Assistant.

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install pytest-homeassistant-custom-component ruff
.venv/bin/python -m pytest
.venv/bin/ruff check . && .venv/bin/ruff format --check .
python3 scripts/gen_translations.py   # after changing entity names
```

Test fixtures in `tests/fixtures` are pages captured from a real ISG (see the README there).

## License

MIT, see [LICENSE](LICENSE).
