r"""Phone as a vibration sensor, live (28 Dec 2026).

1. Phone: install phyphox, open "Acceleration (without g)", menu -> "Allow remote access". It shows an address
   such as http://192.168.1.23:8080. Phone and computer on the same Wi-Fi.
2. Put the phone flat on the machine (or a fan / washing machine to try it) while it runs normally.
3. Computer: start the broker (broker/run-broker.sh), then
       python -I run_phone.py http://192.168.1.23:8080 --machine FN201 --every 10
   The first 5 readings (2 s each) become the normal reference; after that every reading is judged and published
   on plant/C/FN201/FN201P1/condition, so the planner's live table shows it.
Stop with Ctrl+C. A phone samples a few hundred times a second: trends only (unbalance, looseness, a change).
"""
import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import edge as E                                      # noqa: E402
import edge_inputs as I                               # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phone_url")
    ap.add_argument("--machine", default="FN201")
    ap.add_argument("--axis", default="accZ")
    ap.add_argument("--every", type=float, default=10.0, help="seconds between readings")
    ap.add_argument("--no-broker", action="store_true")
    a = ap.parse_args()

    src = I.PhyphoxSource(a.phone_url, axis=a.axis, seconds=2.0)
    try:
        src.start()
    except Exception as e:
        print(f"phone not reachable at {a.phone_url}: {e}"); sys.exit(2)
    node = E.EdgeNode(a.machine, "phone accelerometer", None, "C", adapter=I.PhoneVibration())
    link = None
    if not a.no_broker:
        import edge_mqtt as Q
        link = Q.MqttLink(f"pcm-phone-box-{a.machine}")
        print("broker:", "connected" if link.wait_connected() else "not reachable - messages are held until it is")

    print("recording the normal reference: keep the machine running normally ...")
    refs = []
    while len(refs) < 5:
        time.sleep(2.2)
        r = src.read()
        if src.last_error:
            print("  phone:", src.last_error); continue
        refs.append(r); print(f"  reference reading {len(refs)}/5 ({r['fs']:.0f} samples per second)")
    node.record_reference_from("normal", refs, datetime.now())
    print("reference recorded. Judging every", a.every, "s (Ctrl+C to stop)")
    try:
        while True:
            time.sleep(a.every)
            m = node.measure(src.read(), "normal", datetime.now())
            sent = node.send(link) if link else 0
            print(f"{m['time']}  {m['status']:<12} health {m['health']}  {m['fault'][:80]}"
                  + (f"  (sent {sent}, held {len(node.outbox.q)})" if link else ""))
    except KeyboardInterrupt:
        pass
    finally:
        if link:
            link.close()


if __name__ == "__main__":
    main()
