#!/usr/bin/env python3
"""Check plugins in this monorepo against the house style and print one JSON line.

Usage:
    check_house_style.py [--root <repo>] [--exceptions <file>] [plugins/<name> ...]

With no plugins named, checks every folder in <root>/plugins/. Check ids: desc-match, license,
script-paths, future-annotations, readme-sections, evals, pyright-include, gitignore.
Known exceptions come from house-style-exceptions.json next to this skill's SKILL.md, shaped
{"<plugin>": {"<check id>": "<reason>"}}; --exceptions points somewhere else.

Output: {"ok": bool, "failures": [{"plugin", "check", "detail"}], "excepted": [{"plugin", "check"}]}
"failures" holds only failures that aren't excepted. Exit 0 when there are none, 1 when there are,
2 on a usage or input error (output {"ok": false, "error": "..."}).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DEFAULT_EXCEPTIONS = Path(__file__).resolve().parent.parent / "house-style-exceptions.json"
LICENSE_LINE = "MIT. See [LICENSE](LICENSE)."
WORKSPACE_IGNORE = "plugins/*/skills/*-workspace/"
INVOCATION = re.compile(r"(?<![\w/.-])(?:python3?|bash|sh)(?:\s+-\S+)*\s+(\S+)")
GOOD_SCRIPT_PATH = re.compile(r'"\$\{CLAUDE_(?:SKILL_DIR|PLUGIN_ROOT)\}/[^"\s]*"')
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*#*\s*$")


class InputError(Exception):
    pass


def load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise InputError(f"{path} is not a JSON object")
    return data


def frontmatter(text: str) -> str:
    if not text.startswith("---\n"):
        return ""
    end = text.find("\n---", 4)
    return text[4:end] if end != -1 else ""


def skill_files(plugin: Path) -> list[Path]:
    return sorted(plugin.glob("skills/*/SKILL.md"))


def check_desc_match(root: Path, plugin: Path, manifest: dict) -> list[str]:
    entries = [e for e in load_json(root / ".claude-plugin/marketplace.json").get("plugins", [])
               if isinstance(e, dict) and e.get("name") == plugin.name]
    if not entries:
        return ["no entry in marketplace.json"]
    if manifest.get("description") != entries[0].get("description"):
        return ["plugin.json description differs from its marketplace.json entry"]
    return []


def check_license(root: Path, plugin: Path, manifest: dict) -> list[str]:
    problems = []
    if not (plugin / "LICENSE").is_file():
        problems.append("no LICENSE file")
    if manifest.get("license") != "MIT":
        problems.append('plugin.json license is not "MIT"')
    skills = skill_files(plugin)
    if not skills:
        problems.append("no skills/*/SKILL.md")
    for skill in skills:
        if not re.search(r"^license:\s*[\"']?MIT[\"']?\s*$", frontmatter(skill.read_text()), re.M):
            problems.append(f"{skill.relative_to(plugin)} frontmatter lacks license: MIT")
    return problems


def check_script_paths(root: Path, plugin: Path, manifest: dict) -> list[str]:
    problems = []
    for skill in skill_files(plugin):
        lines = skill.read_text().splitlines()
        # Frontmatter is skipped: allowed-tools must list the unquoted form too, to match how
        # Claude Code compares commands against it.
        start = lines.index("---", 1) + 1 if lines[:1] == ["---"] and "---" in lines[1:] else 0
        for number, line in enumerate(lines[start:], start + 1):
            for match in INVOCATION.finditer(line):
                token = match.group(1)
                if re.search(r"(^|/)scripts/", token) and not GOOD_SCRIPT_PATH.match(token):
                    problems.append(f"{skill.relative_to(plugin)}:{number}: {token}")
    return problems


def check_future_annotations(root: Path, plugin: Path, manifest: dict) -> list[str]:
    future = re.compile(r"^from __future__ import annotations\b", re.M)
    return [f"{path.relative_to(plugin)} lacks from __future__ import annotations"
            for path in sorted(plugin.glob("skills/*/scripts/**/*.py"))
            if not future.search(path.read_text())]


def check_readme_sections(root: Path, plugin: Path, manifest: dict) -> list[str]:
    readme = plugin / "README.md"
    if not readme.is_file():
        return ["no README.md"]
    sections: dict[str, list[str]] = {}
    current = None
    for line in readme.read_text().splitlines():
        heading = HEADING.match(line)
        if heading:
            current = heading.group(1)
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    problems = [f"no {name} heading" for name in ("Install", "License") if name not in sections]
    if "License" in sections and "\n".join(sections["License"]).strip() != LICENSE_LINE:
        problems.append(f'License section does not read "{LICENSE_LINE}"')
    return problems


def check_evals(root: Path, plugin: Path, manifest: dict) -> list[str]:
    evals = plugin / "evals"
    if not any(evals.glob("*/prompt.md")) and not any(evals.glob("*/case.yaml")):
        return ["no evals/<case>/ with prompt.md or case.yaml"]
    return []


def check_pyright_include(root: Path, plugin: Path, manifest: dict) -> list[str]:
    config = root / "pyrightconfig.json"
    if not config.is_file():
        return ["no root pyrightconfig.json"]
    folder = f"plugins/{plugin.name}"
    for entry in load_json(config).get("include", []):
        entry = str(entry).strip("/")
        while entry.startswith("./"):
            entry = entry[2:]
        if entry == folder or entry.startswith(folder + "/"):
            return []
    return [f"pyrightconfig.json include does not cover {folder}"]


def check_gitignore(root: Path, plugin: Path, manifest: dict) -> list[str]:
    path = root / ".gitignore"
    lines = path.read_text().splitlines() if path.is_file() else []
    if WORKSPACE_IGNORE not in (line.strip() for line in lines):
        return [f"root .gitignore does not ignore {WORKSPACE_IGNORE}"]
    return []


CHECKS = {
    "desc-match": check_desc_match,
    "license": check_license,
    "script-paths": check_script_paths,
    "future-annotations": check_future_annotations,
    "readme-sections": check_readme_sections,
    "evals": check_evals,
    "pyright-include": check_pyright_include,
    "gitignore": check_gitignore,
}


def run(root: Path, names: list[str], exceptions: dict) -> dict:
    failures: list[dict] = []
    excepted: list[dict] = []
    for name in names:
        plugin = root / "plugins" / name
        manifest = load_json(plugin / ".claude-plugin/plugin.json")
        allowed = exceptions.get(name, {})
        for check, func in CHECKS.items():
            problems = func(root, plugin, manifest)
            if problems and check in allowed:
                excepted.append({"plugin": name, "check": check})
            else:
                failures += [{"plugin": name, "check": check, "detail": p} for p in problems]
    return {"ok": not failures, "failures": failures, "excepted": excepted}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Check plugins against the house style.")
    parser.add_argument("--root", default=".", help="repo root (default: current folder)")
    parser.add_argument("--exceptions", default=str(DEFAULT_EXCEPTIONS))
    parser.add_argument("plugins", nargs="*", help="plugins/<name> folders to check")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    try:
        names = [Path(p).name for p in args.plugins] or sorted(
            p.name for p in (root / "plugins").iterdir() if p.is_dir())
        for name in names:
            if not (root / "plugins" / name).is_dir():
                raise InputError(f"no plugin folder plugins/{name}")
        result = run(root, names, load_json(Path(args.exceptions)))
    except (InputError, OSError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 2
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
