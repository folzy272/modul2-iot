"""Two sensors and one virtual signal lamp. Run via python -m simulator.machine."""
import math
import queue
import time
from .common import close, connect, publish


def values(age, ramp):
    # Smooth load increase plus a repeatable small oscillation. RMS in mm/s.
    v = 2.40 + min(age * 0.0015 + ramp, 5.3) + 0.052 * math.sin(age * 0.72)
    t = 41.0 + 1.7 * math.sin(age / 39.0) + 0.25 * math.sin(age * 0.4)
    return round(v, 3), round(t, 2)


def main():
    commands = queue.SimpleQueue()
    c, stop = connect("machine", ["lamp/set", "test/set"], lambda *pair: commands.put(pair))
    lamp, mode, one_shot = "OFF", "NORMAL", None
    origin = next_point = time.monotonic()
    pause_until = ramp = 0.0
    try:
        while not stop.wait(0.08):
            now = time.monotonic()
            while not commands.empty():
                topic, action = commands.get()
                if topic == "lamp/set" and action in ("ON", "OFF"):
                    lamp = action
                    publish(c, "lamp/state", lamp, True)
                    print("lamp", lamp, flush=True)
                elif topic == "test/set":
                    if action in ("SPIKE", "INVALID"):
                        one_shot = action
                        pause_until = 0.0
                    elif action == "GAP":
                        pause_until = now + 16
                        one_shot = None
                    elif action in ("NORMAL", "RAMP"):
                        mode, pause_until, one_shot = action, 0.0, None
                        if mode == "NORMAL":
                            origin, ramp = now, 0.0
            if now < next_point or not c.is_connected():
                continue
            next_point = now + 2
            publish(c, "lamp/state", lamp, True)
            publish(c, "mode", "GAP" if now < pause_until else mode)
            if now < pause_until:
                continue
            if mode == "RAMP":
                ramp += 0.035
            v, t = values(now - origin, ramp)
            if one_shot == "SPIKE":
                v = 9.6
            elif one_shot == "INVALID":
                v, t = -1, None
            one_shot = None
            packet = {"ts": round(time.time(), 3), "v": v, "t": t}
            publish(c, "raw", packet)
            print(packet, flush=True)
    finally:
        close(c, "machine")


if __name__ == "__main__":
    main()
