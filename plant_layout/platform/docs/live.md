# Live health from the edge boxes, and the condition on the NFC tag (28 Dec)

Module: `modules/mqtt-live.js` (browser `window.PCM_LIVE`, node `module.exports`). No outside library.
Tests: `tests/run_live_tests.js` (offline), `tests/run_live_broker_test.js` (real broker), `tests/ndef_cond_check.py` (reference bytes from edge.py), the `live` step in `tests/chrome_modules_run.js`.

## The story in short

- **Task:** show in the planner what the edge boxes in `edge_monitoring` report: the current condition of every measurement point, where the reading came from, and how old it is. A technician's phone should also be able to put that condition on the point's NFC tag and read it back from the tag.
- **Problem:** the boxes publish over MQTT, but the planner is one HTML page with no server and no outside libraries. A browser cannot open a plain MQTT (TCP) connection. Also, the condition messages and the tag record must agree to the byte, or a phone and a box would write different tags.
- **Solution:** a small MQTT 3.1.1 client over WebSocket written for this page (Mosquitto already offers MQTT over WebSockets on port 9001), a table that keeps the newest message per point, and a JavaScript copy of the tag format whose bytes are compared with `edge.py` itself.

## 1. Start the broker

The test broker is Mosquitto 2 in WSL Docker (container `pcm-mosquitto`, settings in `edge_monitoring/broker/mosquitto.conf`).

- Port **1883**: plain MQTT, used by the edge boxes (Python, paho-mqtt).
- Port **9001**: MQTT over WebSockets, used by the planner in the browser.
- Both ports are open on the test computer only (127.0.0.1). There is no password and no TLS: test use only.

Start it from Git Bash (the `< /dev/null` stops wsl from waiting for input):

```
MSYS_NO_PATHCONV=1 wsl -e sh edge_monitoring/broker/run-broker.sh < /dev/null     # from the repository root
```

Check it: `MSYS_NO_PATHCONV=1 wsl -e docker ps --filter name=pcm-mosquitto < /dev/null` should say "Up".

## 2. Connect the planner

1. Open `index.html` in Chrome or Edge (double-click is fine: a page opened from disk may connect to `ws://127.0.0.1`).
2. Header menu **Live health > Live health table**.
3. The broker field shows `ws://127.0.0.1:9001` (the default). Press **Connect**.
4. The state line goes "connecting", then "connected, receiving plant/#". The dot next to "Live health" in the header turns green.
5. The broker sends the newest stored ("retained") message of every point at once, so the table fills straight away. After that each new message updates its row.
6. **Disconnect** stops the connection and the automatic reconnect.

The broker address is saved in this browser only (localStorage key `plantcm.live.url.v1`). It is a setting of the computer, not of the plant, so it is **not** in the project file; the project data format is unchanged.

If the broker stops, the page tries again after 1, 2, 4, 8, 15 and then every 30 seconds, and subscribes again once it is back. The state line says when the next try is.

## 3. The table, column by column

One row per measurement point. A point is the message's `id` (for example `GB103P1` = point 1 of machine GB103). If two messages of the same point arrive, the newer one is shown: the later `time` wins; at the same time, the higher `seq` of the same box wins; at the same time from a different box or the phone, the one that arrived last wins. An older message that arrives late (for example from a box that was offline and now sends what it kept) is counted but does not replace the newer row.

| Column | Meaning |
|---|---|
| Point | `id` of the message: the measurement point label ID used by the edge box. |
| Machine | `machine` of the message. |
| Planner item | The planner item with a label whose ID equals the point ID ("label = point") or the machine ("label = machine"), from the project's labels table (Labels menu). If no label matches but an asset tag or a sensor point_id is spelled exactly like the machine or point, that item is shown and marked "no label". Otherwise "not in this plan"; the point is still listed. |
| Chapter | Machine-guide chapter the box judges with, e.g. "3.3 gearbox". |
| Status | **ok** (green): health 0.7 or more. **alert** (red): health below 0.7, the box names a fault. **sensor_fault** (amber): the measuring chain is broken (flat, clipped or frozen signal), not the machine. **judge_error** (amber): the module could not judge this reading. **no_reference** (grey): no normal reference recorded for this operating band, so nothing can be judged. |
| Health | 1.00 = the same as the machine's own normal reference, 0.00 = at or past the alarm limit. "-" when there is no health (sensor fault, judge error, no reference). |
| Fault | The box's fault text (the first 70 characters; the whole text shows when you hold the mouse over it). |
| Time | Time stamp written by the box or the phone, `YYYY-MM-DDTHH:MM`, without a time zone. |
| Age | Hours between this message and the **newest message seen from any point**, not this computer's clock. Reason: the simulated plant runs on its own clock (January 2027), and a real box clock may differ from the PC. 0.0 h = this is (one of) the newest. |
| no data | Shown, and the row greyed, when the age is **more than 2 hours** (2.0 h exactly is not yet "no data"), or when the time cannot be read. The edge server uses the same 2-hour rule to notice a silent box. |
| Source | **box** = the edge box (`source: edge`, topic `plant/<area>/<machine>/<point>/condition`). **phone** = a technician's portable reading (`source: route`, topic `plant/route/<point>/condition`). |
| Box | Serial of the box (`box`), e.g. `GB103-B1`. A replacement box has a new serial. Phone readings have none ("-"). |
| Seq | Message number of that box: 1, 2, 3, ... A gap means a lost message. Phone readings count from 100001. |
| Tag | Button "Write condition to tag", shown only where Web NFC works (see section 5). |

The line above the table gives the counts: points, points in alert, points with no data, messages received, messages older than the one shown, and unreadable messages (not JSON, or no `status`).

An empty retained message on a topic means "this topic was cleared on the broker". It is not a message; the row that came from that topic is removed.

## 4. What the client does (MQTT 3.1.1 over WebSocket)

- WebSocket with subprotocol `mqtt`, binary frames.
- CONNECT with a clean session, a random client ID `pcm-planner-xxxxxxxx` and keepalive 30 s. Clean session means the broker keeps nothing for the planner while it is away; the retained messages give the current state on every connect.
- SUBSCRIBE to `plant/#` with QoS 1 (QoS 1 = "at least once": the broker resends until the client confirms).
- PUBLISH in: QoS 0 and QoS 1. Every QoS 1 message is confirmed with PUBACK.
- PINGREQ every 15 s (half the keepalive). If nothing comes back within 30 s the link is taken as dead, closed and reopened.
- One WebSocket frame may hold part of a packet or several packets; the reader collects bytes until each packet is complete. The packet length field (1 to 4 bytes, 7 bits per byte) is read even when it is split across frames.
- The planner only listens. It never publishes.

## 5. The condition on the NFC tag (phone)

The edge box writes two NDEF text records on the point's tag (`edge.py`, `EdgeNode._tag_update` and `NfcTag.image`). The planner builds the same two records:

1. `URN:PCM:<ID>`: the same text as the QR code (`PCM_LABELS.payload(id)`).
2. `PCM-COND/1 ` + compact JSON with the keys in this order: `b` operating band, `f` fault (first 120 characters), `h` health, `m` machine chapter, `rd` reference date, `ref` reference numbers, `s` status, `t` time. The JSON is written exactly like Python's `json.dumps(sort_keys=True, separators=(",", ":"))`: numbers as Python floats (`1.0`, `1e-05`, `1e+16`), non-ASCII letters as `\uXXXX`.

Each text record is: status byte 2 (UTF-8, language code of 2 letters), `en`, then the text. A record whose payload is below 256 bytes uses the short form (1-byte length), otherwise a 4-byte length.

**The reference numbers.** The MQTT message carries the reference date (`ref_date`) but not the reference numbers. So "Write condition to tag" first reads the tag:
- If the tag belongs to another point, nothing is written ("This tag belongs to X, not Y").
- If the tag has reference numbers with the same reference date, they are kept.
- Otherwise the new record has `ref: null`. A portable reading needs those numbers, so do not overwrite a good tag with a message whose reference date is newer than the tag's, unless the box will rewrite the tag soon (the box rewrites it on every status or fault change and at least every 6 hours).

**Steps on the phone (Chrome on Android):**
1. Open the planner over **https** as a normal page (Web NFC does not work on a page opened from a file, over http, or inside a frame).
2. Live health > Live health table > Connect (the phone must reach the broker over `wss://`; see Limits).
3. On the point's row press **Write condition to tag**. Allow NFC when Chrome asks.
4. Hold the phone to the tag and keep it there: the page reads the tag, writes both records, and reads them back. The line under the table says "Written and read back." or what went wrong.
5. To look at a tag: **Live health > Read a condition tag > Read the tag**, then hold the phone to it. The page shows status, health, fault, time, band, chapter and whether a reference is on the tag, and "Show it in the planner" when a planner label matches.

Without Web NFC the table shows one line instead of the button: "Writing NFC tags needs Chrome on Android, with the planner opened over https as a normal page (not inside a frame)." The tag reader also accepts **pasted tag bytes in hex** (the tag memory as `NfcTag.image` makes it, or a bare NDEF message), so a tag dump from an NFC app or from edge.py can be checked on a PC.

## 6. Tests and what they prove

Every test was run twice; both runs gave the same result files.

| Test | What was checked | Result |
|---|---|---|
| `node run_live_tests.js` (offline) | MQTT packets against hand-written bytes (CONNECT, SUBSCRIBE, PUBLISH QoS 0 and 1, PUBACK, PINGREQ, DISCONNECT); the length field at 0, 127, 128, 16383, 16384, 2097151, 2097152 and 268435455 and a malformed 5-byte length; one packet split at every byte, three packets in one frame, a 20 000-byte packet in 1000-byte frames; the client against a fake WebSocket (CONNECT, SUBSCRIBE, PUBACK, ping, reconnect with back-off, keepalive timeout, disconnect, refused login); newest per point, cleared topics, bad payloads, age and "no data", colours, planner match, HTML escaping; the JSON writer against Python on 3222 numbers and 592 characters; the NDEF bytes against edge.py for 7 conditions; Web NFC write, read-back, keep-reference and wrong-tag refusal with a fake NDEFReader | 128 of 128 |
| `node run_live_broker_test.js` (real broker) | see section 7 | 21 of 21 |
| `chrome_modules_run.js`, step `live` (headless Chrome, no broker) | menu present; 6 injected messages give 5 rows with the right colours (the 6th is older and does not replace); the planner item shown for a label match; the "no data" row; no NFC button and the one-line note; HTML in a fault is escaped; pasted tag bytes are read and "Show it in the planner" selects the machine. With `PCM_LIVE_BROKER=1` also step `liveBroker`: the page's own client against the real broker | all steps pass, errors: [] (also with the broker step) |

**NDEF bytes against edge.py.** `tests/ndef_cond_check.py` imports `edge.py` (unchanged) and prints, for 7 fixed conditions, the record text, the NDEF message and the whole tag image (`NfcTag.image`) in hex. The JavaScript builds the same from the same message and reference and compares byte for byte. The 7 cases cover: reference numbers of awkward sizes (1e-05, 0.0001, 1e15, 1e16, 123456.0, -0.0, 0.1+0.2), health exactly 1.0, no health and no reference, non-ASCII text (umlauts, °, a check mark, an emoji, quotes, backslash, tab), a fault longer than 120 characters, the no_reference status, and a long record (payload over 255 bytes, so the 4-byte record length and the 3-byte TLV length are used). All 7 are identical in all three forms, and the JavaScript reader reads the Python image back.

## 7. Real broker test (done 28 Dec on the test computer)

`run_live_broker_test.js` uses node 26's built-in WebSocket (it supports the `mqtt` subprotocol) with the same client code as the page, and Python paho-mqtt on port 1883 as the publisher. Only topics under `plant/TEST/` are used.

1. The JS client connects to `ws://127.0.0.1:9001` and subscribes.
2. Python publishes 3 messages, retained, QoS 1; the broker confirms all; the JS client receives all 3 and answers with PUBACK. Live delivery has the retain flag off.
3. A newer message (seq 3) replaces the row; an older one sent later (seq 2) does not.
4. A client that connects later gets the 3 retained messages at once, with the retain flag on, and the retained copy of GB is the newest (seq 3).
5. The broker container is stopped (`docker stop -t 1`). The client notices, keeps trying with back-off (at least 2 waits), and after `docker start` reconnects and subscribes again by itself. The 3 retained messages survived the restart (persistence is on) and arrive again. A message published after the restart arrives, which proves the subscription was renewed.
6. The test topics are cleared (empty retained payload): the rows disappear, and a fresh client finds nothing left.

The headless-Chrome test can also run the page's own client against the broker: `set PCM_LIVE_BROKER=1` (PowerShell `$env:PCM_LIVE_BROKER='1'`) before `node chrome_modules_run.js` adds the step `liveBroker` (connect from the page opened as a file, a paho message appears as a row, PUBACK sent, cleared, disconnected).

## 8. Limits (what was checked and what was assumed)

- **Checked:** the client against the real Mosquitto 2 broker from node and from headless Chrome on Windows, page opened from disk (file://), broker on 127.0.0.1.
- **Not checked, assumed:** a phone. Web NFC writing and reading were tested only with a fake NDEFReader. On a real phone, Chrome builds the NDEF bytes itself from the records we give it; we assume it uses the same short/long record rule as edge.py (NFC Forum text record, status byte, "en"). Whether the "read first, then write, then read back" sequence works in one hold of the phone, or needs the tag to be tapped again, is not known until it is tried on a device.
- **An embedded frame (assumed, not tried):** a copy of the page shown inside a sandboxed frame on another https site. It very probably cannot reach `ws://127.0.0.1:9001`: browsers block plain `ws://` from https pages (mixed content), and the frame's content rules may block outside connections altogether. Web NFC is not allowed inside cross-origin frames. So the live table and the tag writing need the page opened directly (from disk on the PC, or over https on the phone).
- **Phone to broker:** a phone cannot reach `127.0.0.1` of the computer. It needs the broker on the plant network with **wss://** (TLS) because the page is https, and a password. The test broker has neither: it listens on the test computer only. Setting that up is a site job (listener with certfile/keyfile and password_file in mosquitto.conf).
- **No login and no TLS in the client yet.** `encodeConnect` can send a user name and password, but the page has no fields for them. `wss://` works in the browser without extra code once the broker has a certificate.
- **The planner only shows; it stores nothing.** Messages are kept in memory while the page is open. Closing the page forgets them; the broker's retained messages bring the current state back on the next connect, but not the history.
- **Matching** relies on the label IDs. The edge simulation uses its own point IDs (`GB103P1`), which are not planner label IDs (`MP-26-...`); real boxes should be configured with the planner's label IDs, or their rows show "not in this plan".
- **Age** is relative to the newest message seen. If all boxes stop at once, every row keeps its age and none shows "no data". The edge server's silence check (2 missed hours on its own clock) covers that case.
