"""Fail when requirements.lock disagrees with the pins in pyproject.toml.

CI installs from requirements.lock, so a version bumped only in pyproject.toml
(as Dependabot does) would never actually be installed or tested.
Every pinned dependency in pyproject.toml (main and optional groups) must
appear in requirements.lock with the same version.
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PIN = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*==\s*([^\s;#]+)")


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def pins(lines: list[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for line in lines:
        match = PIN.match(line)
        if match:
            found[normalise(match.group(1))] = match.group(2)
    return found


def project_requirements(pyproject: Path) -> list[str]:
    project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {})
    requirements = list(project.get("dependencies", []))
    for group in project.get("optional-dependencies", {}).values():
        requirements.extend(group)
    return requirements


def check(pyproject: Path, lock: Path) -> list[str]:
    requirements = project_requirements(pyproject)
    wanted = pins(requirements)
    locked = pins(lock.read_text(encoding="utf-8").splitlines())
    problems = [f"{req!r} in pyproject.toml is not pinned with '=='" for req in requirements if not PIN.match(req)]
    for name, version in sorted(wanted.items()):
        if name not in locked:
            problems.append(f"{name}=={version} is in pyproject.toml but missing from requirements.lock")
        elif locked[name] != version:
            problems.append(f"{name}: pyproject.toml pins {version}, requirements.lock has {locked[name]}")
    return problems


def main() -> int:
    problems = check(ROOT / "pyproject.toml", ROOT / "requirements.lock")
    if problems:
        print("requirements.lock is out of sync with pyproject.toml:")
        for problem in problems:
            print(f"  - {problem}")
        print("Update requirements.lock to the same versions (and any sub-dependencies they need).")
        return 1
    print("requirements.lock matches pyproject.toml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
