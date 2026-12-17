"""Run from repo root with python -m unittest discover -s tests -v."""
import json
import math
import re
import tempfile
import unittest
from pathlib import Path

from simulator.analytics import Window, forecast, parse, trend
from tools.prepare import prepare

ROOT = Path(__file__).resolve().parents[1]


def packet(ts, v=2.5, t=40):
    return json.dumps(dict(ts=ts, v=v, t=t))


class DataTests(unittest.TestCase):
    def setUp(self):
        self.w = Window()
        self.addCleanup(self.w.close)

    def add(self, ts, v=2.5, t=40):
        return self.w.add(packet(ts, v, t), ts)

    def test_two_channels_and_exact_left_boundary(self):
        self.add(100, 10, 90)
        self.add(101, 2, 39)
        self.add(3699, 3, 40)
        last = self.add(3700, 4, 44)
        self.assertEqual(last['count'], 3)
        self.assertEqual([last[k] for k in ('vmin', 'vavg', 'vmax')], [2, 3, 4])
        self.assertEqual([last[k] for k in ('tmin', 'tavg', 'tmax')], [39, 41, 44])

    def test_invalid_does_not_shift_window(self):
        self.add(1)
        for v, t in [(-1, 40), (51, 40), (2, -41), (2, 151), (None, 40), (1, None),
                     (True, 41), ('3', 30), (math.nan, 41), (2, math.inf)]:
            self.assertIsNone(self.add(2, v, t))
        self.assertEqual(self.w.rejected, 10)
        self.assertEqual(self.add(3)['count'], 2)

    def test_malformed_or_delayed(self):
        for v in ['{', 'null', '{}', '[]', '{"ts":60,"v":22}', packet(1), packet(104)]:
            self.assertIsNone(parse(v, 100))
        self.assertEqual(parse(packet(100, 0, -40), 100), (100, 0, -40))

    def test_duplicate_and_reverse_time(self):
        self.add(2)
        self.assertIsNone(self.add(2))
        self.assertIsNone(self.add(1))
        self.assertEqual(self.add(3)['count'], 2)

    def test_sigma_floor_and_warmup(self):
        for i in range(10):
            value = self.add(i * 2)
            self.assertEqual(value['warm'], 'OFF')
        self.assertEqual(self.add(20)['z'], 0)
        r = self.add(22, 2.7)
        self.assertEqual((r['z'], r['spike'], r['alarm']), (5, 'ON', 'ON'))
        self.assertEqual(self.add(24)['alarm'], 'ON')
        self.assertEqual(self.add(36)['alarm'], 'OFF')

    def test_spike_stays_in_history_but_not_in_fit(self):
        for i in range(20):
            self.add(i * 2, 2 + i * .01)
        r = self.add(40, 9.6)
        self.assertGreater(r['z'], 3)
        self.assertAlmostEqual(r['slope'], .3)
        self.assertEqual(r['eta'], 'Поріг досягнуто')
        self.assertEqual(self.add(42, 2.21)['vmax'], 9.6)

    def test_gap_requires_new_baseline(self):
        for i in range(11):
            self.add(i * 2)
        self.assertFalse(self.w.stale(28))
        self.assertTrue(self.w.stale(29))
        self.assertEqual(self.add(31)['warm'], 'OFF')

    def test_trend_and_forecast(self):
        slope = trend([(i * 6, 3 + i * .01) for i in range(11)])
        self.assertAlmostEqual(slope, .1)
        self.assertEqual(forecast(3.1, slope, 7.1), '40.0 хв')
        self.assertEqual(forecast(2.1, -.1, 7.1), 'Без зростання')
        self.assertEqual(forecast(2.1, 0, 7.1), 'Без зростання')
        self.assertEqual(forecast(2.1, None, 7.1), 'Збір даних')
        self.assertEqual(forecast(7.1, None, 7.1), 'Поріг досягнуто')

    def test_threshold_without_baseline(self):
        r = self.add(0, 7.1)
        self.assertEqual((r['spike'], r['alarm']), ('OFF', 'ON'))

    def test_restart_restores_window(self):
        with tempfile.TemporaryDirectory() as root:
            f = Path(root) / 'stats.db'
            first = Window(f)
            first.add(packet(100), 100)
            first.close()
            second = Window(f)
            self.assertEqual(second.add(packet(102), 102)['count'], 2)
            second.close()


class ConfigTests(unittest.TestCase):
    def test_private_config_is_repeatable(self):
        with tempfile.TemporaryDirectory() as d:
            conf, auth = Path(d) / 'conf', Path(d) / 'auth'
            src = ROOT / 'openhab/conf'
            prepare(src, conf, auth)
            pw = (auth / 'password').read_text().strip()
            prepare(src, conf, auth)
            runtime = (conf / 'things/workshop.things').read_text()
            self.assertTrue(pw in runtime and len(pw) == 48)
            self.assertNotIn(pw, (src / 'things/workshop.things.in').read_text())
            self.assertIn('host="mosquitto"', runtime)

    def test_channel_links_and_sitemap(self):
        conf = ROOT / 'openhab/conf'
        items = (conf / 'items/workshop.items').read_text()
        things = (conf / 'things/workshop.things.in').read_text()
        ui = (conf / 'sitemaps/machine.sitemap').read_text()
        keys = set(re.findall(r'Type \w+ : (\w+)', things))
        links = set(re.findall(r'mqtt:topic:shop:unit:(\w+)', items))
        names = set(re.findall(r'^(?:Group|Number|Location|String|Switch) (\w+)', items, re.M))
        self.assertEqual(keys, links)
        self.assertFalse(set(re.findall(r'item=(\w+)', ui)) - names)

    def test_metrics_json_contract(self):
        things = (ROOT / 'openhab/conf/things/workshop.things.in').read_text()
        fields = set(re.findall(r'v4/metrics".*?JSONPATH:\$\.(\w+)', things))
        w = Window()
        self.assertEqual(set(w.add(packet(60), 60)), fields)
        w.close()


if __name__ == '__main__':
    unittest.main()
