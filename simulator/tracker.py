"""Synthetic route across the workshop. The openHAB rule owns the geofence."""
import math
import queue
import time
from .common import close, connect, publish

LAT, LON = 50.4500, 30.5200
ROUTE = [(-170, -56), (-108, -56), (-62, -18), (-24, 0), (29, 0),
         (69, 24), (112, 54), (168, 54)]


def position(step):
    # 5 samples per segment. Return along the same road.
    end = 5 * (len(ROUTE) - 1)
    phase = end - abs((step % (2 * end)) - end)
    i = min(phase // 5, len(ROUTE) - 2)
    w = (phase - i * 5) / 5
    x, y = [a + (b - a) * w for a, b in zip(ROUTE[i], ROUTE[i + 1])]
    lat = LAT + y / 111195.0
    lon = LON + x / (111195.0 * math.cos(math.radians(LAT)))
    return round(lat, 7), round(lon, 7)


def main():
    events = queue.SimpleQueue()
    c, stop = connect("tracker", ["route/set"], lambda _, msg: events.put(msg))
    step, mode, next_point = 0, "AUTO", 0
    try:
        while not stop.wait(0.1):
            while not events.empty():
                option = events.get()
                if option in ("IN", "OUT", "AUTO"):
                    mode, next_point = option, 0
                    if mode != "AUTO":
                        step = 17 if mode == "IN" else 0
            if time.monotonic() < next_point or not c.is_connected():
                continue
            next_point = time.monotonic() + 2
            lat, lon = position(step)
            point = {"ts": int(time.time()), "lat": lat, "lon": lon,
                     "position": f"{lat:.7f},{lon:.7f}", "mode": mode}
            # Do not retain coordinates. A new subscriber waits for a fresh fix.
            publish(c, "gps", point)
            print(point, flush=True)
            if mode == "AUTO":
                step += 1
    finally:
        close(c, "tracker")


if __name__ == "__main__":
    main()
