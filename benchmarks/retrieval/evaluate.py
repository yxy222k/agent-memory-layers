"""Replay the public CLI and independently score supplied answers. No model calls."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1]
HUB = KIT / "examples/external-knowledge/hub"
MAP = KIT / "templates/knowledge-sources.example.json"


def invoke(*args):
    return subprocess.check_output(
        [sys.executable, "-I", "-B", str(KIT / "scripts/aml.py"), *args],
        stderr=subprocess.DEVNULL, encoding="utf-8", timeout=30)


def retrieve(spec, query, hub=HUB, mapping=MAP):
    """Require a matching method, its actual links and both resolved passages."""
    topic = spec["topic"]
    page = hub / "techniques" / topic / spec["method"]
    try:
        hits = invoke("search", "--repo", str(hub), "--technique", topic, query)
        if not any(line.startswith(str(page) + ":") for line in hits.splitlines()):
            return False
        # Read through the same scoped CLI that filters inaccessible pages.
        lines = invoke("search", "--repo", str(hub), "--technique", topic, ".")
        links = set()
        for line in lines.splitlines():
            if line.startswith(str(page) + ":"):
                links.update(re.findall(r"\]\((knowledge://[^)\s]+)\)", line))
        for uri, fragments in spec["evidence"].items():
            if uri not in links:
                return False
            record = json.loads(invoke("knowledge", "read", uri, "--repo", str(hub),
                                       "--sources", str(mapping), "--json"))
            if (record["uri"] != uri or not 1 <= record["first_line"] <= record["last_line"]
                    or not all(fragment in record["text"] for fragment in fragments)):
                return False
        return bool(spec["evidence"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return False


def score(spec, answers, probe=retrieve):
    cases = spec["cases"]
    if not isinstance(answers, dict) or set(answers) - set(cases):
        raise ValueError("expected an object keyed by known question IDs")
    rows = {}
    for key, case in cases.items():
        answer = answers.get(key, "")
        if not isinstance(answer, str):
            raise ValueError("answers must be strings")
        text = " ".join(answer.split())

        def contains(pattern):
            return re.search(r"(?<![\w.+−-])(?:" + pattern + r")(?!\w)", text, re.I)

        rows[key] = {
            "retrieval_hit": probe(spec, case["query"]),
            "condition_complete": all(contains(p) for p in case["conditions"]),
            "attribution_accurate": (all(contains(p) for p in case["attribution"])
                                     and not any(contains(p) for p in spec["contradictions"])),
        }
    rates = {metric: sum(row[metric] for row in rows.values()) / len(rows)
             for metric in next(iter(rows.values()))}
    return {"cases": rows, "rates": rates}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--responses", type=Path, help="JSON object of case ID to answer text")
    args = parser.parse_args()
    try:
        spec = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
        path = args.responses or HERE / "responses.json"
        result = score(spec, json.loads(path.read_text(encoding="utf-8")))
    except (ValueError, OSError):
        parser.error("cannot read benchmark or invalid answer format")
    result["answers"] = "supplied" if args.responses else "synthetic"
    result["retrieval"] = "scoped CLI replay"
    print(json.dumps(result, indent=2))
    return int(any(rate < 1 for rate in result["rates"].values()))


if __name__ == "__main__":
    sys.exit(main())
