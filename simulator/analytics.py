"""An auditable rolling window, independent of the MQTT transport."""
import json
import math
import sqlite3
from statistics import fmean, pstdev

WINDOW = 3600
GAP = 8
MIN_BASE = 10
BASE_SIZE = 30
SIGMA_FLOOR = 0.04


def parse(raw, now):
    try:
        p = json.loads(raw)
        ts, v, t = (p[k] for k in ("ts", "v", "t"))
        if any(type(x) not in (int, float) or not math.isfinite(x) for x in (ts, v, t)):
            return None
        if not (now - 10 <= ts <= now + 2 and 0 <= v <= 50 and -40 <= t <= 150):
            return None
        return ts, v, t
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return None


def trend(points):
    """OLS slope in mm/s per minute. A point is (epoch seconds, vibration)."""
    if len(points) < MIN_BASE:
        return None
    xs = [(x - points[0][0]) / 60 for x, _ in points]
    ys = [y for _, y in points]
    xm, ym = fmean(xs), fmean(ys)
    denom = sum((x - xm) ** 2 for x in xs)
    return (sum((x - xm) * (y - ym) for x, y in zip(xs, ys)) / denom if denom else None)


def forecast(v, slope, limit):
    if v >= limit:
        return "Поріг досягнуто"
    if slope is None:
        return "Збір даних"
    if slope <= 0.01:
        return "Без зростання"
    minutes = (limit - v) / slope
    return f"{minutes:.1f} хв" if minutes <= 1440 else "Понад добу"


class Window:
    def __init__(self, path=":memory:", limit=7.1):
        if not 0 < limit <= 50:
            raise ValueError("VIB_LIMIT must be within (0, 50]")
        self.limit = limit
        self.db = sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS samples (ts REAL PRIMARY KEY, v REAL, t REAL, spike INT)")
        self.last = self.db.execute("SELECT MAX(ts) FROM samples").fetchone()[0]
        self.rejected = 0
        self.alarm_until = 0

    def stale(self, now):
        return self.last is None or now - self.last > GAP

    def add(self, raw, now):
        sample = parse(raw, now)
        if sample is None or (self.last is not None and sample[0] <= self.last):
            self.rejected += 1
            return None
        ts, v, t = sample
        # Use only the preceding contiguous samples; include the new point later.
        prev = self.db.execute("SELECT ts,v FROM samples WHERE ts > ? ORDER BY ts DESC LIMIT ?",
                               (ts - 120, BASE_SIZE)).fetchall()
        base, previous = [], ts
        for when, value in prev:
            if previous - when > GAP:
                break
            base.append(value)
            previous = when
        warm = len(base) >= MIN_BASE
        z = (v - fmean(base)) / max(pstdev(base), SIGMA_FLOOR) if warm else 0.0
        spike = warm and abs(z) > 3.0
        if spike or v >= self.limit:
            self.alarm_until = now + 14
        with self.db:
            self.db.execute("DELETE FROM samples WHERE ts <= ?", (ts - WINDOW,))
            self.db.execute("INSERT INTO samples VALUES (?,?,?,?)", (ts, v, t, int(spike)))
        self.last = ts
        stats = self.db.execute("SELECT COUNT(*), MIN(v), AVG(v), MAX(v), MIN(t), AVG(t), MAX(t) "
                                "FROM samples").fetchone()
        # A high but physically possible spike belongs to min/avg/max, not to the OLS fit.
        recent = self.db.execute("SELECT ts,v FROM samples WHERE ts > ? AND spike=0 ORDER BY ts",
                                 (ts - 120,)).fetchall()
        slope = trend(recent) if warm else None
        out = dict(zip(("count", "vmin", "vavg", "vmax", "tmin", "tavg", "tmax"), stats))
        eta = forecast(v, slope, self.limit)
        if spike and v < self.limit:
            eta = "Аномалія"
        out.update(ts=ts, v=v, t=t, z=z, limit=self.limit, slope=slope or 0.0, eta=eta,
                   warm="ON" if warm else "OFF", spike="ON" if spike else "OFF",
                   alarm="ON" if now < self.alarm_until else "OFF")
        return {k: round(x, 5) if isinstance(x, float) else x for k, x in out.items()}

    def close(self):
        self.db.close()
