"""Build a new model snapshot from historical JSON observations or session logs."""
import argparse
import json
from pathlib import Path

from .core import LOG_SCHEMA, atomic_json, train


def observations(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(data, list):
        yield from data
        return
    if data.get("schema") != LOG_SCHEMA:
        raise ValueError(f"{path}: expected a session log or an array of pair observations")
    for round_ in data["rounds"]:
        if round_["outcome"] == "choice" and round_["presented"] is True:
            yield {
                "id": f"{data['run_id']}:{round_['number']}",
                **{key: data[key] for key in ("scope", "point", "mode")},
                "test": data["hidden"], "reference": round_["reference"],
                "test_side": round_["test_side"], "choice": round_["choice"],
            }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--point", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--include-sim", action="store_true")
    parser.add_argument("inputs", type=Path, nargs="+")
    args = parser.parse_args()
    if args.out.exists() or args.out.resolve() in {p.resolve() for p in args.inputs}:
        parser.error("Use a new output path for the model")
    try:
        model = train((row for path in args.inputs for row in observations(path)),
                      args.scope, args.point, args.include_sim)
        atomic_json(args.out, model.to_json(), exclusive=True)
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    print(f"{args.out}  rows={sum(row[-1] for row in model.counts)}  sha256={model.digest()}")


if __name__ == "__main__":
    main()
