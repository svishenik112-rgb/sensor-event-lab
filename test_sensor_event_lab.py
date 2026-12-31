import json
import subprocess
import sys
import unittest
from sensor_event_lab import analyze, generate, validate

def report(events):
    return analyze(json.dumps(e) for e in events)

class Tests(unittest.TestCase):
    def test_deterministic(self):
        self.assertEqual(list(generate(seed=7)), list(generate(seed=7)))
    def test_seed(self):
        self.assertNotEqual(list(generate(seed=1)), list(generate(seed=2)))
    def test_clean(self):
        events = list(generate(3, 8))
        self.assertEqual(len(events), 24)
        self.assertTrue(all(not validate(e) for e in events))
        self.assertEqual(report(events)["unique_events"], 24)
        self.assertEqual(report(events)["sequence_gap_observations"], 0)
    def test_network(self):
        events = list(generate(1, 20, scenario="network"))
        self.assertEqual([e["value"] for e in events if e["kind"]=="connection"], ["online","offline","online","offline"])
    def test_noise(self):
        r = report(generate(2, 20, scenario="noise"))
        self.assertEqual(r["duplicate_records"],4)
        self.assertEqual(r["sequence_gap_observations"],4)
        self.assertEqual(r["invalid"],0)
    def test_missing(self):
        event = next(generate())
        del event["synthetic"]
        self.assertTrue(validate(event))
    def test_disallow_real_data(self):
        e = next(generate()); e["synthetic"] = False
        self.assertTrue(validate(e))
    def test_zone_mismatch(self):
        e = next(generate()); e["zone"] = "zone-002"
        self.assertTrue(validate(e))
    def test_timestamp(self):
        e = next(generate()); e["time"] = "2027-02-30T00:00:00Z"
        self.assertTrue(validate(e))
    def test_invalid_values(self):
        e = next(generate()); e["value"] = float("nan")
        self.assertTrue(validate(e))
        e["value"] = True
        self.assertTrue(validate(e))
    def test_wrong_type(self):
        e = next(generate()); e["sequence"] = True
        self.assertTrue(validate(e))
    def test_reorder(self):
        a,b,*_ = generate(1, 2)
        self.assertEqual(report([b,a])["out_of_order_records"],1)
    def test_invalid_json(self):
        self.assertEqual(analyze(["broken", "[]", ""])["invalid"],2)
    def test_limits(self):
        for n in (0, 1000):
            with self.assertRaises(ValueError):
                list(generate(n, 1))
    def test_cli(self):
        gen = subprocess.run([sys.executable, "-m", "sensor_event_lab", "generate", "--zones", "2", "--rounds", "20", "--scenario", "noise"], capture_output=True, text=True)
        self.assertEqual(gen.returncode, 0)
        chk = subprocess.run([sys.executable, "-m", "sensor_event_lab", "check","--strict-delivery"], input=gen.stdout, capture_output=True, text=True)
        self.assertEqual(chk.returncode, 1)
        self.assertEqual(json.loads(chk.stdout)["duplicate_records"],4)

if __name__ == "__main__":
    unittest.main()
