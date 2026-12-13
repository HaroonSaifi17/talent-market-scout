"""Rebuild the two historical runs through the compiled graph."""

import json
from pathlib import Path

from .report import markdown

CASES = {
    "clear": ({"role": "Data Engineer", "days": 90}, None),
    "ambiguous": ({"role": "Designer", "days": 30}, {"role": "Senior Product Designer"}),
}


def request(name):
    return dict(
        location="United States",
        work="Remote",
        currency="USD",
        mode="snapshot",
        level="",
        review=False,
        target=8,
        **CASES[name][0],
    )


def save(folder: Path, brief):
    folder.mkdir(parents=True, exist_ok=True)
    for filename, value in [("brief", brief), ("questions", brief["run_notes"]["questions"])]:
        (folder / f"{filename}.json").write_text(
            json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        )
    (folder / "brief.md").write_text(markdown(brief))


def run(name):
    from .graph import begin, build, resume

    graph = build()
    result = begin(graph, name, request(name))
    if reply := CASES[name][1]:
        assert result["__interrupt__"][0].value["kind"] == "clarify"
        result = resume(graph, name, reply)
    return result["brief"]


if __name__ == "__main__":
    for name in CASES:
        save(Path("samples") / name, run(name))
