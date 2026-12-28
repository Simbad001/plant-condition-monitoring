# Edge monitoring

Started 28 Dec 2026.

## The story

- **Task:** every machine keeps its own *normal* condition, measures its *current* condition, compares the two on the spot and sends only the result. When one part fails, another part takes over.
- **Problem:** if every machine streams raw signals to a server, you need a fast network and a server that never stops. When either one fails, nobody knows how the machines are doing.
- **Solution:** one small edge box per machine.
  - It stores the normal reference.
  - It judges each reading with the machine-guide module from `machine_guide`, which is imported but never changed.
  - It sends a short condition message of about 300 bytes.
  - It keeps messages while the link is down.
  - It writes the latest condition and the reference into the NFC/RFID tag on the machine's label.

  A technician's phone can read that tag even when the network, the server and the box are all down.

## How it fits together

```
 machine ── sensors ──► edge box ── condition message (MQTT-style topic) ──► server / planner
                          │  normal reference per operating band
                          │  judges every reading, keeps messages while offline
                          └─ writes ──► NFC tag on the label (also carries the QR text)
                                           ▲
                          technician's phone taps it: ID + last condition + reference
                          + portable reading judged against that reference
```

### The label (one ID, three ways to read it)

1. **QR code:** "URN:PCM:<ID>", from `plant_layout/platform/modules/labels.js`. It never changes.
2. **NFC tag, first record:** the same text as the QR code, so the chip still identifies the point if the QR code is painted over.
3. **NFC tag, second record:** "PCM-COND/1 {...}". It holds the time, status, health, fault, operating band, reference date and the reference numbers. The edge box rewrites it when the status or fault changes, and at least every 6 hours.

### What each failure looks like

| failure | what the system does |
|---|---|
| sensor (broken cable, frozen transmitter, clipping) | sends **sensor_fault**, never a machine fault; opens a task; the task closes only when the repaired sensor gives a good reading |
| a reading the module cannot judge | sends **judge_error** and opens a task; the box keeps running |
| network | the box keeps judging and holds messages (oldest dropped and counted only when full); they arrive in order later |
| server | same as the network: nothing is lost |
| edge box | the server notices the silence after 2 missed hours and opens one task; the tag still holds the last condition and the reference; a replacement box gets the reference back from the server copy |
| operating band with no reference | **no_reference**, not an alarm |
| machine repaired | the server shows "re-record reference" until a new reference arrives |

## How to read the numbers

- **health:** 1 means the same as the machine's own normal reference; 0 means at or past the alarm limit. Below 0.7 the box names a fault and the status becomes **alert**. This is the same rule the 64 machine-guide modules use.
- **seq:** each box numbers its messages 1, 2, 3 and so on. A missing number on the server means a lost message. A replacement box has a new serial (box) and starts again at 1.
- **reference:** the mean of the features of 5 healthy runs. It is recorded at commissioning and again after every repair.

## Results (28 Dec 2026)

`scenario.py` runs a 72-hour plant: five machines, one reading per hour. The machines are 1.1 pump, 2.1 motor, 3.3 gearbox, 7.1 conveyor and 9.1 transformer. Full report: `scenario-report.md`.

| check | result |
|---|---|
| messages on the server | 355: 352 from the boxes (360 minus the 8 hours the conveyor box was dead) and 3 portable readings |
| lost messages | 0, through a 10-hour network outage and a 4-hour server outage |
| false alarms | 0 in 280 healthy readings |
| gearbox pitting | first alert at hour 16, severity 0.13 (it started at 0.05 at hour 12) |
| data sent | 110 kB of condition messages instead of 97 MB of raw signals, 879 times less |
| route tasks | 5 opened, 5 closed |
| repeat run | two runs give byte-identical report, log and state files |

`test_edge.py` has 24 tests, all passing, and two runs give identical output.

To prove the tests are real, three deliberate breaks were tried on a scratch copy, and each one was caught:

| break | tests failed |
|---|---|
| sensor check switched off | 3 |
| messages not held | 2 |
| tag rewritten for every number change | 1 |

The first break also showed that a flat signal crashes the gearbox module (division by zero). That is why the box now reports judge_error instead of stopping.

## Files

| file | what it is |
|---|---|
| `edge.py` | the library: Adapter, SensorCheck, NfcTag, Outbox, EdgeNode, Server, PortableMeter |
| `scenario.py` | the 72-hour story; writes `scenario-report.md`, `scenario-log.txt`, `scenario-state.json` |
| `test_edge.py` | the tests |
| `edge_camera.py` | thermal camera as an edge box: boxes drawn on the picture, masked snapshot on an alert |
| `camera_scenario.py` | 72-hour thermal camera story; writes `camera-report.md` |
| `test_camera.py` | camera and photo tests |

Run them with `python -I scenario.py` and `python -I test_edge.py`. The scenario takes about 1 minute; the tests take about 1 minute.

## Real connections (stage 1, 28 Dec 2026)

### Real message broker

- **Broker:** Mosquitto 2 in WSL Docker, started by `broker/run-broker.sh`, configured by `broker/mosquitto.conf`.
  - Port 1883 carries MQTT for the boxes; port 9001 carries MQTT over WebSockets for the planner.
  - Both ports are open to the local computer only.
  - Persistence is on, so subscriptions and queued messages survive a broker restart.
- **Software:** `edge_mqtt.py` holds MqttLink (the box side: QoS 1, retained) and ServerBridge (the server side: persistent session).
- **Tests:** `test_live_broker.py` has 19 tests, all passing, and two runs agree. The broker is really stopped and started with `docker stop` / `docker start`, and the server is really disconnected.
- **What the real broker taught us (both fixed):**
  1. A server that is connected but not yet subscribed misses messages. The server now counts as ready only after the broker confirms the subscription (SUBACK).
  2. With persistence off, a broker restart lost the messages sent just after it. Persistence is now on.

### Modbus reader

- **Software:** `edge_inputs.py`, class ModbusSource.
  - Reads 4-20 mA channels (stored as microamps), int16 or uint16 registers.
  - Below 3.6 mA or above 21 mA, the channel counts as a broken wire, after NAMUR NE 43 (still to be checked against the standard).
  - A device that does not answer gives "no reading", never a machine fault.
- **Tests:** `test_inputs.py` has 18 tests, all passing, and two runs agree. The conveyor (7.1) values travel as 4-20 mA over real Modbus TCP, and its faults are named the same as without Modbus.
  - The Modbus device in the test is a small server written for the test, so reader and device are two separate implementations of the protocol.
  - The reader can also be pointed at a real PLC with a Modbus TCP server, for example OpenPLC. That was not tried here.

### Phone as a sensor (phyphox)

- **Software:** `edge_inputs.py` holds PhyphoxSource (reads the phyphox remote-access interface) and PhoneVibration, which judges the phone signal on:
  - overall level (RMS);
  - impacts (crest factor and kurtosis);
  - three frequency bands: 1-10 Hz, 10-50 Hz, and 50 Hz up to half the sample rate.
- **Runner:** `run_phone.py <phone address>` records the reference from 5 readings, then judges and publishes on a timer.
- **Tested against:** a stand-in server that answers in the documented phyphox format (still to be checked with a real phone). A test with a real phone is still open.

### Still open

1. A real Android phone with phyphox: run `run_phone.py`.
2. Blank NFC stickers, to write the live condition to a tag.
3. The planner on a normal https page (for example GitHub Pages): Web NFC works only there.

## Cameras (28 Dec 2026)

**Photo on a route reading (step 1).** The technician can add a photo to a portable reading: `PortableMeter.reading(..., photo=(bytes, caption))`. The message carries only the photo's name, size and fingerprint (a short SHA-256), never the picture. The server attaches the photo to the point and to every task still open there, keeps the same picture only once, and accepts a photo that arrives late because the server was down.

**Fixed thermal camera (step 3).** `edge_camera.py` makes a thermal camera behave like any other edge box. Boxes are drawn on the picture (motor body, drive-end bearing, cable lug, plus a patch of wall as background). For each box the camera takes the hottest pixel minus the background temperature, the "rise". The normal reference is the mean rise of 5 healthy pictures. A box running 10 K above its normal rise gives health 0.7, the same alert line as the machine modules. A bearing or lug above 90 deg C is an alert whatever its rise. Judging by rise means a hot afternoon lifts every box together and is not a fault.

On an alert the camera keeps a snapshot on the box and names it in the message. The snapshot keeps only the boxes: everything else is set to the background value, so a person walking past is never stored or sent. A covered lens (flat picture), a lost frame or a saturated picture is a sensor fault, not a machine fault.

**72-hour story** (`camera_scenario.py`, `camera-report.md`): 31 of 31 healthy hours normal with the hall between 14 and 30 deg C and a person walking past every 5 hours. The bearing starts heating at hour 30 (+0.6 K an hour); first alert at hour 47, at 10.2 K above normal. A cloth over the lens at hours 44-45 opened a sensor task; the technician's handheld reading used the reference on the NFC tag and attached a photo; the task closed when the camera saw again. 26.9 kB of messages instead of 2.76 MB of pictures (103 times less); 25 masked snapshots (120.0 kB) stay on the box.

**Health as sent is rounded down** to 2 decimals (`shown_health`), and the status is decided from that value, so the number and the status always agree. Before, 0.697 was sent as 0.70 with status ok although the fault was already named. Shared cases in `docs/shared-cases` check the same limits as PlantPulse.

**Tests:** `test_camera.py` 18 of 18. Breaking the masking, the background reference, the absolute limit or the duplicate-photo check each makes a test fail.

**Limits:** synthetic pictures; the 10 K step and 90 deg C limit are planning values (still to be checked); emissivity taken as correct. A camera in a workplace needs works council agreement (BetrVG section 87) and a GDPR check before it is installed; aim it at the machine only.

## Real hardware, later

- **Edge box:** any small industrial computer or smart data logger that can run Python, or that does the same comparison in its own firmware. Sensors connect over 4-20 mA or IEPE, or over Modbus from existing transmitters.
- **Messages:** MQTT with QoS 1 to a broker such as Mosquitto. The topic is already in each message: `plant/<area>/<machine>/<point>/condition`.
- **Tag:** a dual-interface NFC tag (ISO 15693 by radio, I2C by wire), so the box can write it and any NFC phone can read it. The memory sizes and write endurance must be checked in the data sheet. A steady machine causes about 1,700 writes a year.

## Limits

- **Everything is simulated:** the boxes, the network, the server and the tag. The tag image follows the NFC Type 5 layout (capability container plus NDEF text records), but no real chip has been written yet, and no independent NDEF reader was installed to cross-check it.
- **Operating bands:** the machine-guide modules do not model load, so the band logic is tested only by the "no reference" case.
- **Portable readings:** in the simulation they use the same signals as the fixed sensor. A real portable meter differs a little because of its own sensor, mounting and calibration.
- **Route readings:** they are a safety net, one reading instead of one per hour.
- **Not a safety system:** condition monitoring does not replace trips such as overpressure or overspeed, which stay separate and hard-wired.

## Not done yet

- Show in the planner where each reading came from (box, phone tap or route). The live health table itself is done: `../plant_layout/platform/docs/live.md`.
- Writing the tag image to a real NFC chip with an Android phone, using the Web NFC code already in labels.js.
