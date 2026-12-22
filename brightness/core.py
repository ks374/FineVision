"""Frozen pair likelihood, adaptive reference selection and round journal."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from hashlib import sha256
from math import exp, isfinite, log2
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

TESTS = tuple(range(10, 81, 10))
REFERENCES = tuple(range(10, 91, 10))
SIDES = ("L", "R")
LIMIT = 6
MODEL_SCHEMA = "finevision.brightness.model.v1"
LOG_SCHEMA = "finevision.brightness.session.v1"


def now():
    return datetime.now(timezone.utc).isoformat()


def atomic_json(path, value, *, exclusive=False):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                            prefix=f".{path.name}.", delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            if exclusive and os.name == "nt":
                tmp.rename(path)
            elif exclusive:
                os.link(tmp, path)
            else:
                tmp.replace(path)
        finally:
            stream.close()
            tmp.unlink(missing_ok=True)


@dataclass(frozen=True)
class Model:
    scope: str
    point: str
    training_modes: tuple
    # test, reference, test side, test choices, all choices
    counts: tuple
    bandwidth: float = 12.0
    prior_weight: float = 2.0

    @classmethod
    def simulation(cls):
        return cls("*", "*", (), ())

    def probability(self, test, reference, side):
        """P(choose test | test level, reference level, test side)."""
        prior = 0.02 + 0.96 / (1 + exp(-(test - reference) / 12))
        wins = self.prior_weight * prior
        total = self.prior_weight
        for t, r, s, k, n in self.counts:
            if s == side:
                weight = exp(-((test-t)**2 + (reference-r)**2) / (2*self.bandwidth**2))
                wins += weight * k
                total += weight * n
        # Keep rare counter-evidence possible even for large historical samples.
        return 0.01 + 0.98 * wins / total

    def to_json(self):
        return {"schema": MODEL_SCHEMA, **asdict(self)}

    @classmethod
    def from_json(cls, data):
        if data["schema"] != MODEL_SCHEMA:
            raise ValueError("Unknown model schema")
        model = cls(data["scope"], data["point"], tuple(data["training_modes"]),
                    tuple(tuple(row) for row in data["counts"]),
                    data["bandwidth"], data["prior_weight"])
        if not model.scope or not model.point or not (
            isfinite(model.bandwidth) and model.bandwidth > 0
            and isfinite(model.prior_weight) and model.prior_weight > 0
        ):
            raise ValueError("Invalid model scope or smoothing parameters")
        if not set(model.training_modes) <= {"real", "sim", "mouse"}:
            raise ValueError("Unknown model training mode")
        if bool(model.training_modes) != bool(model.counts):
            raise ValueError("Model training provenance and counts disagree")
        keys = set()
        for t, r, s, k, n in model.counts:
            if not (t in REFERENCES and r in REFERENCES and s in SIDES
                    and type(k) is int and type(n) is int and 0 <= k <= n and n > 0):
                raise ValueError("Invalid model count")
            if (t, r, s) in keys:
                raise ValueError("Duplicate model count")
            keys.add((t, r, s))
        return model

    def digest(self):
        payload = json.dumps(self.to_json(), sort_keys=True, ensure_ascii=True)
        return sha256(payload.encode("utf-8")).hexdigest()


def train(rows, scope, point, include_sim=False):
    bins = {}
    modes = set()
    seen = {}
    for row in rows:
        if row["scope"] != scope or row["point"] != point:
            continue
        mode = row["mode"]
        if mode not in {"real", "sim", "mouse"}:
            raise ValueError(f"Unknown training mode: {mode}")
        if mode != "real" and not include_sim:
            continue
        t, r, side, choice = (row[key] for key in ("test", "reference", "test_side", "choice"))
        if t not in REFERENCES or r not in REFERENCES or side not in SIDES or choice not in SIDES:
            raise ValueError(f"Invalid pair observation: {row}")
        if "id" in row:
            values = (mode, t, r, side, choice)
            if row["id"] in seen:
                if seen[row["id"]] != values:
                    raise ValueError(f"Conflicting observation ID: {row['id']}")
                continue
            seen[row["id"]] = values
        k, n = bins.get((t, r, side), (0, 0))
        bins[t, r, side] = (k + int(side == choice), n + 1)
        modes.add(mode)
    if not bins:
        raise ValueError(f"No eligible observations for {scope}/{point}")
    return Model(scope, point, tuple(sorted(modes)),
                 tuple((*key, *value) for key, value in sorted(bins.items())))


def entropy(probabilities):
    return -sum(p * log2(p) for p in probabilities if p > 0)


def information_gain(posterior, likelihood):
    predictive = sum(posterior[t] * likelihood[t] for t in TESTS)
    return entropy((predictive, 1-predictive)) - sum(
        posterior[t] * entropy((likelihood[t], 1-likelihood[t])) for t in TESTS
    )


@dataclass(frozen=True)
class Trial:
    number: int
    reference: int
    test_side: str
    gains: dict

    def public(self):
        return {"number": self.number, "reference": self.reference,
                "test_side": self.test_side, "gains_bits": self.gains}


class Session:
    def __init__(self, folder, model, mode, scope, point, rng, protocol=None):
        self.folder = Path(folder)
        self.model = model
        self.mode = mode
        self.scope = scope
        self.point = point
        self.rng = rng
        self.hidden = rng.choice(TESTS)
        self.posterior = dict.fromkeys(TESTS, 1 / len(TESTS))
        self.trial = None
        self.rounds = []
        self.status = "running"
        self.started = now()
        self.protocol = protocol or {}
        self._sides = ["L", "L", "L", "R", "R", "R"]
        rng.shuffle(self._sides)
        self._save()

    def begin(self):
        if self.trial:
            raise RuntimeError("Previous attempt still open")
        if self.status != "running":
            return None
        used = {row["reference"] for row in self.rounds if row["presented"] is not False}
        number = len(self.rounds) + 1
        side = self._sides[number - 1]
        gains = {}
        for r in REFERENCES:
            if r not in used:
                likelihood = {t: self.model.probability(t, r, side) for t in TESTS}
                gains[r] = information_gain(self.posterior, likelihood)
        reference = max(gains, key=gains.get)
        self.trial = Trial(number, reference, side, gains)
        self._save()
        return self.trial

    def finish(self, outcome, choice=None, *, presented=True, timing=None):
        if self.trial is None:
            raise RuntimeError("No open attempt")
        if outcome == "choice":
            if choice not in SIDES or presented is not True:
                raise ValueError("A choice requires a shown pair and a valid side")
        elif choice is not None or outcome not in {
            "fixation_timeout", "choice_timeout", "aborted", "error"
        }:
            raise ValueError("Invalid attempt outcome")
        trial = self.trial
        before = self.posterior
        if outcome == "choice":
            weights = {}
            for t, p in before.items():
                likelihood = self.model.probability(t, trial.reference, trial.test_side)
                weights[t] = p * (likelihood if choice == trial.test_side else 1-likelihood)
            mass = sum(weights.values())
            self.posterior = {t: weight / mass for t, weight in weights.items()}
        self.rounds.append({
            **trial.public(), "at_utc": now(), "outcome": outcome,
            "choice": choice, "presented": presented, "timing": timing or {},
            "posterior_before": before, "posterior_after": self.posterior,
            "entropy_bits": entropy(self.posterior.values()),
            "selected_gain_bits": trial.gains[trial.reference],
        })
        self.trial = None
        if outcome in {"aborted", "error"}:
            self.status = outcome
        elif len(self.rounds) == LIMIT:
            self.status = "complete"
        self._save()

    def stop(self, outcome):
        if self.trial:
            self.finish(outcome, presented=None)
        elif self.status == "running" or outcome == "error":
            self.status = outcome
            self._save()

    def public(self):
        maximum = max(self.posterior.values())
        return {"scope": self.scope, "point": self.point, "mode": self.mode,
                "status": self.status, "posterior": self.posterior,
                "map_levels": [level for level, mass in self.posterior.items()
                               if maximum - mass < 1e-12],
                "active": self.trial.public() if self.trial else None,
                "rounds": self.rounds}

    def _save(self):
        atomic_json(self.folder / "session.json", {
            **self.public(), "schema": LOG_SCHEMA, "run_id": self.folder.name,
            "started_utc": self.started, "hidden": self.hidden,
            "protocol": self.protocol, "model_sha256": self.model.digest(),
            "model": self.model.to_json(),
        })


@dataclass(frozen=True)
class Sample:
    timestamp: float
    x: float
    y: float


class Dwell:
    def __init__(self, duration, max_gap):
        self.duration = duration
        self.max_gap = max_gap
        self.last = None
        self.region = None
        self.start = None

    def update(self, sample, region):
        if sample is None or region is None:
            self.region = None
            self.start = None
            return None
        time = sample.timestamp
        if self.last is not None and time <= self.last:
            return None
        if self.last is None or time - self.last > self.max_gap or region != self.region:
            self.start = time
            self.region = region
        self.last = time
        return region if time - self.start >= self.duration else None
