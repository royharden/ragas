"""Synthetic lexical comparison using the pinned Ragas collections API."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile

PIN = "298b68274234c060deacab3cf5fb52aa3a20e885"
NOTE = "Lexical presence is not factual correctness."


def load_cases(path):
    cases, seen = [], set()
    with Path(path).open(encoding="utf-8") as source:
        for number, line in enumerate(source, 1):
            try:
                case = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"line {number}: malformed JSON ({exc.msg})") from exc
            if not isinstance(case, dict) or set(case) != {"id", "reference", "response"}:
                raise ValueError(f"line {number}: expected id, reference, response fields")
            if any(not isinstance(value, str) for value in case.values()):
                raise ValueError(f"line {number}: all values must be strings")
            if not case["id"].strip() or case["id"] in seen:
                raise ValueError(f"line {number}: empty or duplicate ID")
            seen.add(case["id"])
            cases.append(case)
    if not cases:
        raise ValueError("dataset contains zero cases")
    return sorted(cases, key=lambda case: case["id"])


def score_case(case):
    # Lazy import: validate all input before loading Ragas; telemetry is off first.
    os.environ["RAGAS_DO_NOT_TRACK"] = "true"
    from ragas.metrics.collections import ExactMatch, StringPresence
    values = {"reference": case["reference"], "response": case["response"]}
    return {**case, "exact_match": lexical_value(ExactMatch(), values),
            "string_presence": lexical_value(StringPresence(), values)}


def lexical_value(metric, values):
    # At this pin these async methods do not suspend. Avoid Windows asyncio's
    # internal loopback listener; fail closed if a future metric starts awaiting.
    coroutine = metric.ascore(**values)
    try:
        coroutine.send(None)
    except StopIteration as result:
        return result.value.value
    finally:
        coroutine.close()
    raise RuntimeError("lexical metric unexpectedly suspended; recheck pinned API")


def build_report(path):
    cases = load_cases(path)
    return {"upstream_commit": PIN, "note": NOTE, "count": len(cases),
            "cases": [score_case(case) for case in cases]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    temporary = None
    try:
        report = build_report(args.input)
        content = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=args.output.parent, delete=False) as target:
            temporary = Path(target.name)
            target.write(content)
        os.replace(temporary, args.output)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
