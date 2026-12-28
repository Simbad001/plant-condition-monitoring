# Edge monitoring: 72-hour plant story

Written 28 Dec 2026 by `scenario.py` (run it again to reproduce every number; two runs give identical files).

## The story

- **Task:** every machine should know its own normal condition, judge its current condition on the spot and send only that condition. When one part fails (sensor, network, edge box, server), another part must take over.
- **Problem:** sending raw signals all the time needs a fast network and a working server; when either is down, nobody knows the machine's condition.
- **Solution tested here:** one small edge box per machine keeps the normal reference, judges each reading with the machine-guide module, sends a short condition message, keeps messages while the link is down, and writes the latest condition into the RFID/NFC tag on the machine's label. A technician's phone can read that tag and judge a portable reading against the reference stored on it, with nothing else working.

## How to read the numbers

- **health** runs from 1 (same as the machine's own normal reference) to 0 (at or past the alarm limit). Below 0.7 the box names a fault and the status is **alert**. This is the same rule the 64 machine-guide modules use.
- **status**: ok, alert, sensor_fault (the measuring chain is broken, the machine is not judged), no_reference (no normal reference for the current operating band, so no judgement).
- **seq** is the number each box gives its messages (1, 2, 3 ...). A missing number on the server = a lost message.
- Times are hours after Monday 4 Jan 2027 00:00; one reading per machine per hour.

## Results

| check | result | what it means |
|---|---|---|
| messages received by the server | 355 | 5 boxes x 72 hours = 360 possible, minus 8 hours of the dead conveyor box = 352 from boxes, plus 3 portable readings |
| lost messages (gaps in seq) | 0 | every message held during the network and server outages arrived later |
| duplicates dropped | 0 | a message sent twice is stored once |
| most messages held in one box | 10 (PU101) | the backlog during the longest outage (10 h network) |
| data sent as conditions | 110 kB (about 313 bytes per message) | instead of 97 MB of raw signals: 879 times less |
| false alarms on healthy machines | 0 of 280 healthy readings | |
| gearbox pitting first alert | hour 16, severity 0.13, health 0.4 | pitting started at hour 12 with severity 0.05 and grows by 0.02 per hour |
| pump bearing first alert | hour 50, health 0.0 | the fault was set at hour 50 |
| tag writes | PU101 14, MO102 14, GB103 20, CV104 13, TR105 14 | written on a change or every 6 h, not every hour |
| route tasks | 5 opened, 5 closed | see the task table |

## What took over when something failed

| failure | hours | what kept working |
|---|---|---|
| network area A | 20-29 | the three boxes kept judging and held their messages; the server opened 'no data' tasks after 2 h; the technician read the gearbox tag and took a portable reading; when the network came back the held messages arrived in order and the tasks closed |
| motor vibration sensor cable | 34-39 | the box sent 'sensor fault' instead of a false machine fault; a portable reading showed the motor itself was fine; the task closed when the repaired sensor gave a good reading |
| conveyor edge box | 44-51 | the server noticed the silence; the tag still held the last condition and the reference; the portable reading used that reference; the replacement box got the reference back from the server copy |
| server | 55-58 | all boxes kept judging and holding messages; nothing was lost |
| transformer in a band with no reference | 66-68 | 'no reference' instead of an alarm: a reading taken at overload is not compared with the normal-load reference |

## Route tasks

| point | opened | why | closed | closed by |
|---|---|---|---|---|
| PU101P1 | 2027-01-04T22:00 | no data from the edge box for 3 h: check the box and its network; tap the tag for the last condition and take a portable reading | 2027-01-05T06:00 | data from the edge box arrived again |
| MO102P1 | 2027-01-04T22:00 | no data from the edge box for 3 h: check the box and its network; tap the tag for the last condition and take a portable reading | 2027-01-05T06:00 | data from the edge box arrived again |
| GB103P1 | 2027-01-04T22:00 | no data from the edge box for 3 h: check the box and its network; tap the tag for the last condition and take a portable reading | 2027-01-05T01:00 | a portable reading |
| MO102P1 | 2027-01-05T10:00 | sensor fault: take a portable reading and repair the sensor chain | 2027-01-05T16:00 | a good reading from the repaired sensor |
| CV104P1 | 2027-01-05T22:00 | no data from the edge box for 3 h: check the box and its network; tap the tag for the last condition and take a portable reading | 2027-01-05T23:00 | a portable reading |

## Health every 6 hours

| hour | PU101 | MO102 | GB103 | CV104 | TR105 |
|---|---|---|---|---|---|
| 0 | 0.97 | 0.94 | 0.97 | 0.82 | 0.85 |
| 6 | 1.0 | 0.77 | 0.99 | 0.93 | 0.88 |
| 12 | 0.99 | 0.92 | 1.0 | 0.83 | 0.91 |
| 18 | 0.98 | 0.96 | 0.91 | 0.93 | 0.9 |
| 24 | 0.98 | 0.94 | 0.93 | 0.82 | 0.91 |
| 30 | 0.98 | 0.92 | 0.15 alert | 0.84 | 0.88 |
| 36 | 0.97 | sensor_fault | 0.15 alert | 0.86 | 0.9 |
| 42 | 0.99 | 0.88 | 0.15 alert | 0.93 | 0.89 |
| 48 | 0.96 | 0.95 | 0.15 alert | box dead | 0.89 |
| 54 | 0.0 alert | 0.94 | 0.15 alert | 0.89 | 0.93 |
| 60 | 0.0 alert | 0.95 | 0.15 alert | 0.86 | 0.91 |
| 66 | 0.97 | 0.87 | 0.15 alert | 0.93 | no_reference |

## Final state on the server

| machine | status | last message | health | fault or note |
|---|---|---|---|---|
| PU101 (1.1 centrifugal pump) | ok | 2027-01-06T23:00 (edge) | 1.0 | none |
| MO102 (2.1 induction motor) | ok | 2027-01-06T23:00 (edge) | 0.92 | none |
| GB103 (3.3 gearbox) | alert | 2027-01-06T23:00 (edge) | 0.15 | pitting / distributed flank damage on the pinion (input) (sideband energy x27.2, several orders, mesh Critical |
| CV104 (7.1 belt conveyor) | ok | 2027-01-06T23:00 (edge) | 0.93 | none |
| TR105 (9.1 power transformer) | ok | 2027-01-06T23:00 (edge) | 0.93 | none |

## Limits

- Everything here is software: the boxes, the network, the server and the tag are simulated. The tag image follows the NFC Type 5 layout (capability container + NDEF text records), but it has not been written to a real chip.
- The machine-guide modules do not model load, so the operating-band logic is only tested by the 'no reference' case.
- The portable reading uses the same simulated signals as the box; a real portable meter has its own sensor, mounting and calibration, so its numbers differ a little from the fixed sensor's.
- A route reading is a safety net, not an equal replacement: it is one reading, not one per hour.
- Condition monitoring is not a safety system: trips (overpressure, overspeed) stay separate and hard-wired.

## Event log

```
2027-01-04T00:00  PU101 commissioning: normal reference recorded (9 features), copy sent to server
2027-01-04T00:00  MO102 commissioning: normal reference recorded (9 features), copy sent to server
2027-01-04T00:00  GB103 commissioning: normal reference recorded (16 features), copy sent to server
2027-01-04T00:00  CV104 commissioning: normal reference recorded (6 features), copy sent to server
2027-01-04T00:00  TR105 commissioning: normal reference recorded (10 features), copy sent to server
2027-01-04T20:00  network of area A DOWN
2027-01-04T22:00  SERVER: PU101P1: route task opened - no data from the edge box for 3 h: check the box and its network; tap the tag for the last condition and take a portable reading
2027-01-04T22:00  SERVER: MO102P1: route task opened - no data from the edge box for 3 h: check the box and its network; tap the tag for the last condition and take a portable reading
2027-01-04T22:00  SERVER: GB103P1: route task opened - no data from the edge box for 3 h: check the box and its network; tap the tag for the last condition and take a portable reading
2027-01-05T01:00  technician taps GB103 tag (network down): URN:PCM:GB103P1, last condition 2027-01-05T01:00: alert, health 0.4, 'pitting / distributed flank damage on the pinion (input) (si'
2027-01-05T01:00  portable reading GB103 against the tag's reference: alert, health 0.15
2027-01-05T01:00  SERVER: GB103P1: route task closed by a portable reading
2027-01-05T06:00  network of area A back
2027-01-05T06:00  SERVER: PU101P1: route task closed by data from the edge box arrived again
2027-01-05T06:00  SERVER: MO102P1: route task closed by data from the edge box arrived again
2027-01-05T10:00  SERVER: MO102P1: route task opened - sensor fault: take a portable reading and repair the sensor chain
2027-01-05T12:00  portable reading MO102 with the technician's own sensor: ok, health 0.82 (the motor itself is fine)
2027-01-05T12:00  SERVER: MO102P1: machine condition covered by a portable reading (health 0.82, ok); sensor still to be repaired
2027-01-05T16:00  SERVER: MO102P1: route task closed by a good reading from the repaired sensor
2027-01-05T20:00  CV104 edge box DEAD (power supply failed)
2027-01-05T22:00  SERVER: CV104P1: route task opened - no data from the edge box for 3 h: check the box and its network; tap the tag for the last condition and take a portable reading
2027-01-05T23:00  technician taps CV104 tag (box dead): last condition 2027-01-05T18:00: ok, health 0.93
2027-01-05T23:00  portable reading CV104 against the tag's reference: ok, health 0.92
2027-01-05T23:00  SERVER: CV104P1: route task closed by a portable reading
2027-01-06T04:00  CV104 replacement box CV104-B2 fitted; reference restored from the server copy (dated 2027-01-04T00:00)
2027-01-06T07:00  SERVER DOWN
2027-01-06T11:00  server back
2027-01-06T14:00  PU101 bearing changed (repair logged on the server)
2027-01-06T14:00  SERVER: PU101P1: repair logged - the normal reference must be recorded again
2027-01-06T16:00  PU101 new normal reference recorded after the repair, copy sent to server
2027-01-06T16:00  SERVER: PU101P1: new normal reference recorded after the repair - reminder closed
```
