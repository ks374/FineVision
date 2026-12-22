import json
import random
import tempfile
import unittest
from pathlib import Path

from brightness.core import Model, Session, train, Dwell, Sample, atomic_json


class ProtocolTests(unittest.TestCase):
    def test_model_publish_preserves_existing_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "snapshot.json"
            atomic_json(path, {"revision": 1}, exclusive=True)
            with self.assertRaises(FileExistsError):
                atomic_json(path, {"revision": 2}, exclusive=True)
            self.assertEqual(json.loads(path.read_text()), {"revision": 1})

    def test_rounds_keep_hidden_level_and_select_unused_maximum_gain(self):
        with tempfile.TemporaryDirectory() as folder:
            model = Model.simulation()
            session = Session(Path(folder), model, "sim", "demo", "P1",
                              random.Random(17))
            hidden = session.hidden
            used = set()
            for _ in range(6):
                trial = session.begin()
                self.assertNotIn("hidden", trial.public())
                self.assertNotIn(trial.reference, used)
                self.assertEqual(trial.gains[trial.reference], max(trial.gains.values()))
                used.add(trial.reference)
                session.finish("choice", trial.test_side)
                self.assertEqual(session.hidden, hidden)
                self.assertAlmostEqual(sum(session.posterior.values()), 1)
            self.assertIsNone(session.begin())
            journal = json.loads((Path(folder) / "session.json").read_text())
            self.assertEqual(journal["hidden"], hidden)
            self.assertEqual(len(journal["rounds"]), 6)
            self.assertEqual(journal["status"], "complete")
            self.assertEqual(model, Model.simulation())

    def test_timeout_spends_presentation_without_updating_posterior(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Session(Path(folder), Model.simulation(), "sim", "demo",
                              "P1", random.Random(9))
            before = session.posterior.copy()
            first = session.begin()
            session.finish("choice_timeout")
            self.assertEqual(before, session.posterior)
            self.assertNotEqual(session.begin().reference, first.reference)

    def test_dwell_needs_new_samples_and_resets_at_gaps(self):
        dwell = Dwell(0.15, 0.075)
        self.assertIsNone(dwell.update(Sample(1.00, 0, 0), "L"))
        self.assertIsNone(dwell.update(Sample(1.00, 0, 0), "L"))
        self.assertIsNone(dwell.update(Sample(1.20, 0, 0), "L"))
        self.assertIsNone(dwell.update(Sample(1.26, 0, 0), "L"))
        self.assertIsNone(dwell.update(Sample(1.32, 0, 0), "L"))
        self.assertEqual(dwell.update(Sample(1.38, 0, 0), "L"), "L")

    def test_offline_learning_is_smoothed_and_ignores_simulation_by_default(self):
        rows = [{"scope": "rig", "point": "P1", "mode": "real", "test": 50,
                 "reference": 50, "test_side": "L", "choice": "L"}] * 20
        simulated = dict(rows[0], mode="sim", choice="R")
        model = train(rows + [simulated] * 100, "rig", "P1")
        self.assertEqual(model, train(rows, "rig", "P1"))
        self.assertGreater(model.probability(50, 50, "L"), 0.8)
        self.assertGreater(model.probability(50, 55, "L"), 0.5)
        self.assertEqual(model, Model.from_json(model.to_json()))


if __name__ == "__main__":
    unittest.main()
