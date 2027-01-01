# Development

- [Project structure](#project-structure)
- [Running the checks](#running-the-checks)
- [Continuous integration](#continuous-integration)
- [Beta testing](#beta-testing)
- [Contributing](#contributing)

## Project structure

```
custom_components/opus_greennet/
├── __init__.py           # Integration setup and action registration
├── manifest.json         # Integration metadata and version
├── config_flow.py        # Setup, discovery, re-authentication and reconfiguration
├── discovery.py          # mDNS search, gateway identification by EURID, detection of WebUI 2026 gateways
├── api.py                # REST client: requests, error mapping, event stream splitting, gateway generations (HTTP/basic, HTTPS/token)
├── protocol.py           # Pure helpers that read gateway documents
├── last_change.py        # Works out who switched an output last
├── device_notes.py       # Notes about devices, kept in the config entry
├── health_sensors.py     # System state, backup state and last backup, on the gateway device
├── radio_path.py         # Signal strength directly and through a repeater
├── reception_days.py     # Counts the received telegrams per device and day
├── usage.py              # Counts how long each output was on and how often it switched
├── coordinator.py        # What entities, actions and pages talk to; hands on to its parts
├── gateway/              # The parts of the coordinator, see below
│                         # learn_mode.py starts and ends the learn mode
│                         # radio.py sends one radio request at a time, commands first,
│                         # radio_journal.py remembers the last ones for diagnostics
│                         # settings.py reads and writes the settings of the devices, links.py their links,
│                         # setting_guards.py keeps older values of the gateway from coming back
│                         # connection.py keeps the event stream open and checks that the gateway answers
│                         # inventory.py owns the devices, catalog.py their profiles and product names,
│                         # pairing.py adds, takes over and deletes devices, device_notices.py shows Repairs
│                         # commands.py sends the commands to the devices, each one once,
│                         # telegrams.py applies what the stream tells of devices, feedback.py owns the estimates
│                         # of commands and the checks after them, cover_runs.py times the runs of blinds,
│                         # sent_commands.py knows the echo of own commands, usage_feed.py hands reports to usage.py
│                         # errors.py creates the translated errors
├── const.py              # Constants and EEP mappings
├── readings.py           # Read-only readings of profiles without a dedicated model (from the gateway catalog)
├── wire.py               # Typed JSON boundary helpers
├── stores.py             # Store for every file in .storage: a failed save is logged, also since Home Assistant 2027.1
├── bridge_page/          # The page in the sidebar and its tabs; a new tab adds itself with async_add_tab
│                         # A tab with nav=False has an address but no entry in the row of tabs
├── page_log.py           # Debug log of the page: put @logged or @logged_async right above every new command;
│                         # a field is only logged with its value if it is in PLAIN_FIELDS or DEVICE_FIELDS.
│                         # Scripts send what they catch as the window event opus-page-error
├── start_page/           # Start tab: state, what waits, tasks (six in sight, the rest in groups of _tasks())
├── config_backup/        # Backup tab (see docs/backup-page.md)
│                         # English texts are in the code, German ones in german.py and at the top of each JS file in frontend/;
│                         # link_edit.py links wall switches and sensors to actuators
│                         # ha/ holds the parts of ha_engine.py
│                         # manager_parts/ holds the parts of manager.py, frontend/opus-backup-*.js those of the page
├── rooms.py              # Suggests the gateway's rooms as areas (options dialog)
├── system_check/         # Devices tab with the system check (see docs/system-check.md);
│                         # accepted.py keeps the findings the user ticked off
│                         # standing.py leaves out short dropouts for the sensor
│                         # checks.py rates the devices, reception.py the last days, the texts are at the top of the page's JS file
├── blind_times/          # Travel times tab (see docs/blind-times.md)
│                         # measuring.py owns the measuring and puts values back, the texts are at the top of the page's JS file
├── support_package/       # Support package tab (see docs/support-package.md)
│                         # collect.py picks the fields one by one, layout.py puts them into words,
│                         # report.py joins both and masks the IDs of the gateways in the last step
├── repeater_trial/       # Test of a repeater (see docs/repeater-trial.md)
│                         # trial.py switches and asks, evaluation.py compares the days, the texts are at the top of the page's JS file
├── alarm_outputs.py      # Outputs that an alarm system hangs on, kept in the options of the entry
├── write_access.py       # Opt-in for writing device settings (option, notice in Repairs)
├── travel_time.py        # Travel times entered in Home Assistant for blinds that report none
├── gateway_entity_ids.py # Notice in Repairs that shortens the entity IDs the gateway got from an early version
├── repairs.py            # Repair flows (taking over a device the gateway found; deleting a removed device on the gateway after confirmation)
├── alarm_outputs.py      # Outputs with an alarm system, never switched by the search
├── find_actuator.py      # Finding an actuator: switch it over briefly and restore its state
├── enocean_device.py     # Device and channel data model
├── listeners.py          # Listeners that end with the last gateway
├── entity.py             # Shared entity and device-registry behaviour
├── diagnostics.py        # Redacted diagnostics
├── told_apart.py         # Names of outputs where two devices look alike
├── link_plan/            # Link plan tab (see docs/link-plan.md)
│                         # plan.py builds the plan, finder.py reports which wall switch is pressed,
│                         # names.py keeps the names of unknown wall switches
├── without_ha/           # What works without Home Assistant (see docs/link-plan.md)
│                         # outputs.py rates each output, presses.py remembers the last button
│                         # presses, automations.py finds the automations that are missing
├── floor_plan/           # Floor plan, reached from the devices (see docs/floor-plan.md)
│                         # store.py keeps floors and pictures
│                         # opus-plan-reader.js finds rooms, windows and doors in a picture, in a worker, and knows
│                         # the shapes of rooms; opus-electric-plan.js reads the signs of electrical plans;
│                         # opus-pdf*.js and the .wasm files are pdf.js 6.5.438 (Apache 2.0, see opus-pdf-LICENSE), unchanged
│                         # frontend/opus-plan-*.js hold the parts of the page of the floor plan
├── house/                # House dashboard (see docs/house-dashboard.md)
│                         # store.py keeps the places of other devices, automations.py reads what switches what
├── light.py, switch.py, cover.py, climate.py, lock.py
├── sensor.py, binary_sensor.py, binary_sensor_descriptions.py
├── event.py              # Rocker switches and actuator buttons
├── button.py             # Reference-run, read-settings and gateway learn-mode buttons
├── number.py             # Time and threshold settings (blinds, dimmers, switches)
├── select.py             # Selectable settings of D2-01 switches
├── services.yaml         # Action definitions
├── strings.json          # Translation source
└── translations/         # en, de
tests/
├── conftest.py           # Shared fixtures (real HA core, fake gateway)
├── diagnostics_doubles.py # Plain coordinator double for diagnostics tests
├── fake_gateway.py       # In-process OPUS gateway serving the REST API over HTTP
├── ha_helpers.py         # Config flow and waiting helpers
├── source_files.py       # The Python files that checks of the source text look at
├── fixtures/             # Anonymized parameter catalogs and configurations read from a gateway (one device per actuator type; D2-01-03 once per gateway firmware)
│                         # and the reported functions of the read-only device profiles (checked against readings.py)
├── test_coordinator_behaviour.py # The coordinator from outside: only requests, states and public names
└── test_*.py             # One module per area (api, coordinator, platforms, flows, …)
script/
├── check_coverage.py     # Per-module coverage gate used by CI
└── check_icons.py        # Checks icons.json against the frontend's icon catalogue
blueprints/
└── automation/opus_greennet/   # Importable automation blueprints (not loaded by the integration)
docs/
└── quality/              # Quality scale evidence and gateway protocol contract
```

### Parts of the coordinator

`OpusGreenNetCoordinator` is what entities, actions and pages talk to. Its work is done by the parts in `gateway/`. What is left in it are the public methods that pass a call on, the building of the parts, setup and unload, and the gateway information:

- **One class, one state.** Each part is a class of its own and the only owner of its state. The coordinator keeps its public names and passes them on, constants included.
- **Built in `__init__` of the coordinator.** A part gets only what it needs. What may change later, such as the firmware, comes in as a function. A part never imports `coordinator.py` or uses a name with an underscore of another part.
- **Started in `async_setup`**, if it has something to start. The learn mode has nothing.
- **Ended in `async_unload`.** A part without tasks of its own has `close()`. A part with tasks or a stream has `async_close()`, which cancels them and waits until they are over. After that the part leaves no timer, task or stream behind, shows nothing new and sends nothing new. One exception: ending the learn mode is still sent, nobody else would do it.
- **Every function passed in has a test through the coordinator.** A part tested on its own does not notice when the coordinator passes the wrong one. What nothing else covers is in `tests/test_coordinator_wiring.py`.
- **`diagnostics()` tells what a part holds.** Counts and yes or no only, never a text: a text could be a name or an address. The coordinator collects them in `parts_diagnostics()`, and the diagnostics download shows them under `gateway.parts`. Reading them sends nothing. The connection reports in `stream_diagnostics()`, and a part without a state of its own reports nothing.
- **What may change during a wait is checked again after it.** Use `setting_turn()` for a change to a device that may have to wait: it holds the setting lock and cancels the change if the device was removed meanwhile. `setting_lock()` alone is for work that reads the device again under the lock, as a restore does. Write access is checked again in the same way.
- **Calls run one way.** `tests/test_gateway_parts.py` holds the table of which part may import which. It fails when a part imports another one against the table, when a part imports anything else of the integration than the few modules below the parts (so never the coordinator, an entity platform or a page), when a class of a part grows over 800 lines, or when the coordinator grows. New work goes into a part; the coordinator only passes it on.

In tests, replace a constant or a function in the module that uses it, not in `coordinator.py`.

## Running the checks

Use Python 3.14.

```bash
python -m pip install -r requirements_test.txt
ruff check .
ruff format --check .
python -m mypy
npm ci --ignore-scripts && npm run lint
pytest -v --cov --cov-report=json:coverage.json
python script/check_coverage.py coverage.json
```

The tests run against real Home Assistant core and an
in-process gateway that serves the REST API and its event stream over real HTTP
(`tests/fake_gateway.py`).

## Continuous integration

- CI tests the latest stable Home Assistant release from PyPI (recorded in the
  workflow summary) and a pinned reference version
  (`requirements_test_reference.txt`, currently 2026.11.0) with hassfest built
  from that release; the latest hassfest image runs as an extra signal. If a new release needs a newer Python, CI fails explicitly instead
  of silently testing an older release.
- It runs on pull requests and pushes to `main` and `beta/**` branches, every Monday at 06:17 UTC and on
  manual dispatch.
- Gates: Ruff, dependency compatibility, strict mypy, hassfest, HACS validation, icon check,
  total coverage of at least 97 %, more than 95 % per module and 100 % for the
  config flow. Lifecycle and race suites run three more times.
- `quality_scale.yaml` is validated against the official rule keys by
  `tests/test_quality_scale.py`. It is a self-assessment, not an official
  rating; see the [evidence matrix](quality/quality-scale-evidence.md).

## Beta testing

In the Marketplace, open the integration, choose **Install other version**,
select the beta and restart Home Assistant. Existing entity IDs and rocker event names are kept.

Please check physical controls, low brightness, both channels of 2-channel
actuators, cover position and tilt, climate activity and rapid rocker presses.
Also power-cycle the gateway and reload the integration during a pending
request. Report your gateway firmware, the device EEP and what you observed,
with redacted diagnostics, in the pinned beta issue or a new issue.

## Contributing

See the [project instructions for coding agents](../AGENTS.md) and
[lessons from hardware and CI](quality/lessons-learned.md) for guidance on
reviewing changes and choosing regression tests.

- Open pull requests against `main`, one topic per pull request.
- Pull requests contain no version bump and no CHANGELOG entry; both are part
  of the release.
- Add tests for every behaviour change and keep all CI gates green.
- Reference: [EnOcean over IP](https://www.enocean-alliance.org/ip/),
  [EnOcean Equipment Profiles](https://www.enocean-alliance.org/eep/),
  [Home Assistant developer docs](https://developers.home-assistant.io/).
