"""Validate raw sensor messages and publish fresh aggregates to openHAB."""
import os
import time
from queue import SimpleQueue, Empty
from .analytics import Window
from .common import connect, publish, close


def main():
    q = SimpleQueue()
    window = Window(os.getenv("DB_PATH", "/data/stats.db"), float(os.getenv("VIB_LIMIT", "7.1")))
    c, stop = connect("analysis", ["raw"], lambda _, raw: q.put(raw))
    next_health = bad_until = 0
    try:
        while not stop.is_set():
            try:
                raw = q.get(timeout=0.25)
            except Empty:
                raw = None
            now = time.time()
            if raw is not None:
                out = window.add(raw, now)
                if out is None:
                    bad_until = now + 6
                    print("rejected sample", window.rejected, flush=True)
                else:
                    publish(c, "metrics", out)
                    if out["spike"] == "ON":
                        print("outlier", out["v"], "z =", out["z"], flush=True)
            if now >= next_health and c.is_connected():
                if window.stale(now):
                    status = "Немає даних"
                elif now < bad_until:
                    status = "Відхилено пакет"
                else:
                    status = "Дані коректні"
                publish(c, "quality", status)
                publish(c, "rejected", window.rejected)
                next_health = now + 1
    finally:
        window.close()
        close(c, "analysis")


if __name__ == "__main__":
    main()
