# Thermal camera: 72-hour story

Camera TC201 watches motor MO102 (body, drive-end bearing, cable lug). It keeps a normal reference for each box
and judges every picture itself. It sends a condition message of about 400 bytes per hour and keeps a picture
only when it raises an alert. The picture keeps only the boxes, so a person walking past is never stored.

## Results

- Healthy hours: 31 of 31 judged normal (no false alarm), with the hall between 14 and 30 deg C
  and a person walking past every 5 hours.
- The bearing starts to heat at hour 30. First alert at hour 47, when it ran 10.2 K above normal:
  "drive-end bearing running 10.1 K hotter than its normal rise" (health 0.69, alert below 0.7).
- Cloth over the lens (hours 44-45): sensor fault, route task opened. The technician's handheld reading at hour 45
  judged the bearing against the reference on the NFC tag and attached a photo of the cloth to the task.
- Tasks: sensor opened 20:00 day 2, closed 22:00 by a good reading from the repaired sensor, photos ['TC201P1-2027-01-05T2100-31819f.jpg']
- Data sent: 26.9 kB of messages instead of 2.76 MB of pictures (103 times less). 25 masked snapshots kept on the box (120.0 kB), sent only when someone opens the alert.

## Hour by hour (every 4 hours, plus the events)

| hour | hall deg C | bearing extra K | status | health | fault | snapshot |
|---|---|---|---|---|---|---|
| 0 | 15.1 | 0.0 | ok | 1.0 | normal |  |
| 4 | 15.1 | 0.0 | ok | 0.97 | normal |  |
| 8 | 22.0 | 0.0 | ok | 0.99 | normal |  |
| 12 | 28.9 | 0.0 | ok | 0.99 | normal |  |
| 16 | 28.9 | 0.0 | ok | 0.98 | normal |  |
| 20 | 22.0 | 0.0 | ok | 0.98 | normal |  |
| 24 | 15.1 | 0.0 | ok | 0.99 | normal |  |
| 28 | 15.1 | 0.0 | ok | 0.99 | normal |  |
| 32 | 22.0 | 1.2 | ok | 0.96 | normal |  |
| 36 | 28.9 | 3.6 | ok | 0.89 | normal |  |
| 40 | 28.9 | 6.0 | ok | 0.82 | normal |  |
| 44 | 22.0 | 8.4 | sensor_fault | - | sensor fault: image is flat (broken cable or lost sensor supply) |  |
| 45 | 19.9 | 9.0 | sensor_fault | - | sensor fault: image is flat (broken cable or lost sensor supply) |  |
| 46 | 18.0 | 9.6 | ok | 0.72 | normal |  |
| 47 | 16.3 | 10.2 | alert | 0.69 | drive-end bearing running 10.1 K hotter than its normal rise | TC201P1-000048.thm |
| 48 | 15.1 | 10.8 | alert | 0.67 | drive-end bearing running 10.7 K hotter than its normal rise | TC201P1-000049.thm |
| 52 | 15.1 | 13.2 | alert | 0.6 | drive-end bearing running 13.3 K hotter than its normal rise | TC201P1-000053.thm |
| 56 | 22.0 | 15.6 | alert | 0.52 | drive-end bearing running 15.8 K hotter than its normal rise | TC201P1-000057.thm |
| 60 | 28.9 | 18.0 | alert | 0.46 | drive-end bearing running 17.9 K hotter than its normal rise | TC201P1-000061.thm |
| 64 | 28.9 | 20.4 | alert | 0.39 | drive-end bearing running 20.1 K hotter than its normal rise | TC201P1-000065.thm |
| 68 | 22.0 | 22.8 | alert | 0.31 | drive-end bearing running 22.8 K hotter than its normal rise | TC201P1-000069.thm |

## Server log

- 2027-01-05T20:00 TC201P1: route task opened - sensor fault: take a portable reading and repair the sensor chain
- 2027-01-05T21:00 TC201P1: photo TC201P1-2027-01-05T2100-31819f.jpg attached (cloth hung over the camera)
- 2027-01-05T21:00 TC201P1: machine condition covered by a portable reading (health 0.73, ok); sensor still to be repaired
- 2027-01-05T22:00 TC201P1: route task closed by a good reading from the repaired sensor

## Limits

- Synthetic pictures. A real camera needs its boxes drawn on site and the emissivity set per surface
  (shiny metal reads too cold; a matt sticker fixes it).
- The 10 K alert step and the 90 deg C absolute limit are planning values, still to be checked.
- Pointing a camera in a workplace needs works council agreement and a privacy check before it is installed.
