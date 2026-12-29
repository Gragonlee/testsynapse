
#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Robot Framework dependency scanner.

Usage:
    python dependency_scanner.py /path/to/robot/project

Output:
    ./dependency_scanner.json

The scanner only discovers dependencies. It does not install packages
or modify the scanned project.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

try:
    from robot.api import get_model
except ImportError:
    print(
        "[ERROR] Robot Framework is not installed.\n"
        "Install it first: pip install robotframework",
        file=sys.stderr,
    )
    sys.exit(1)


# Robot Framework standard libraries.
# BuiltIn is automatically available, but is included here for completeness.
BUILTIN_LIBRARIES = {
    "BuiltIn",
    "Collections",
    "DateTime",
    "Dialogs",
    "OperatingSystem",
    "Process",
    "Screenshot",
    "String",
    "Telnet",
    "XML",
}

# Common third-party Robot Framework libraries.
# The package name is the corresponding PyPI distribution name.
THIRD_PARTY_PACKAGES = {
    "SSHLibrary": "robotframework-sshlibrary",
    "SeleniumLibrary": "robotframework-seleniumlibrary",
    "Browser": "robotframework-browser",
    "RequestsLibrary": "robotframework-requests",
    "DatabaseLibrary": "robotframework-databaselibrary",
    "AppiumLibrary": "robotframework-appiumlibrary",
    "FakerLibrary": "robotframework-faker",
    "JSONLibrary": "robotframework-jsonlibrary",
    "ExcelLibrary": "robotframework-excellibrary",
    "ImageHorizonLibrary": "robotframework-imagehorizonlibrary",
    "FTP": "robotframework-ftplibrary",
    "ImapLibrary": "robotframework-imaplibrary",
    "WhiteLibrary": "robotframework-whitelibrary",
    "RPA.Browser.Selenium": "rpaframework",
    "RPA.Browser.Playwright": "rpaframework",
}

ROBOT_FILE_SUFFIXES = {".robot", ".resource"}


def normalize_name(name: str) -> str:
    """Normalize a library name for case-insensitive matching."""
    return name.strip().lower()


def contains_variable(value: str) -> bool:
    """Return True if the value contains Robot Framework variables."""
    return "${" in value or "@{" in value or "&{" in value


def relative_path(path: Path, root: Path) -> str:
    """Return a readable path, preferring a path relative to root."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


class DependencyScanner:
    def __init__(self, project_dir: Path):
        self.project_dir = project_dir.resolve()

        self.scanned_files: set[Path] = set()
        self.scan_errors: list[dict[str, str]] = []

        # Keyed by normalized library name.
        self.libraries: dict[str, dict[str, Any]] = {}

        # Keyed by normalized resource reference.
        self.resources: dict[str, dict[str, Any]] = {}

    def scan(self) -> dict[str, Any]:
        """Scan all Robot files under the project directory."""

        if not self.project_dir.exists():
            raise FileNotFoundError(
                f"Project directory does not exist: {self.project_dir}"
            )

        if not self.project_dir.is_dir():
            raise NotADirectoryError(
                f"Not a directory: {self.project_dir}"
            )

        # First scan every Robot file under the supplied directory.
        # This also discovers resources that are not explicitly imported.
        robot_files = sorted(
            path
            for path in self.project_dir.rglob("*")
            if path.is_file()
            and path.suffix.lower() in ROBOT_FILE_SUFFIXES
        )

        for robot_file in robot_files:
            self._scan_robot_file(robot_file)

        return self._build_report()

    def _scan_robot_file(self, file_path: Path) -> None:
        """Parse a Robot file and process its Settings section."""

        file_path = file_path.resolve()

        if file_path in self.scanned_files:
            return

        self.scanned_files.add(file_path)

        try:
            model = get_model(str(file_path))
        except Exception as exc:
            self.scan_errors.append({
                "file": relative_path(file_path, self.project_dir),
                "error": f"Robot parsing failed: {exc}",
            })
            return

        # Imports are declared in the *** Settings *** section.
        for section in getattr(model, "sections", []):
            if section.__class__.__name__ != "SettingSection":
                continue

            for statement in getattr(section, "body", []):
                statement_type = statement.__class__.__name__

                if statement_type == "LibraryImport":
                    self._handle_library_import(
                        statement,
                        file_path,
                    )

                elif statement_type == "ResourceImport":
                    self._handle_resource_import(
                        statement,
                        file_path,
                    )

    def _handle_library_import(
        self,
        statement: Any,
        source_file: Path,
    ) -> None:
        """Classify and record a Library declaration."""

        library_name = str(getattr(statement, "name", "")).strip()

        if not library_name:
            return

        key = normalize_name(library_name)
        source = relative_path(source_file, self.project_dir)

        entry = self.libraries.setdefault(
            key,
            {
                "name": library_name,
                "type": None,
                "package": None,
                "sources": [],
                "notes": [],
            },
        )

        if source not in entry["sources"]:
            entry["sources"].append(source)

        # Dynamic library names cannot be resolved statically.
        if contains_variable(library_name):
            entry["type"] = "dynamic"
            entry["notes"].append(
                "Library name contains Robot Framework variables; "
                "manual inspection is required."
            )
            return

        # A library declaration may point to a Python file.
        custom_path = self._resolve_custom_library(
            library_name,
            source_file,
        )

        if custom_path is not None:
            entry["type"] = "custom"
            entry["path"] = relative_path(
                custom_path,
                self.project_dir,
            )
            return

        builtin_lookup = {
            normalize_name(name): name
            for name in BUILTIN_LIBRARIES
        }

        third_party_lookup = {
            normalize_name(name): (name, package)
            for name, package in THIRD_PARTY_PACKAGES.items()
        }

        if key in builtin_lookup:
            entry["type"] = "builtin"
            entry["name"] = builtin_lookup[key]
            return

        if key in third_party_lookup:
            canonical_name, package = third_party_lookup[key]
            entry["type"] = "third_party"
            entry["name"] = canonical_name
            entry["package"] = package
            return

        # Unknown library: do not guess its PyPI package name.
        entry["type"] = "unknown"
        if (
            "Package name is not mapped. Check the library documentation "
            "or the project's requirements file."
            not in entry["notes"]
        ):
            entry["notes"].append(
                "Package name is not mapped. Check the library "
                "documentation or the project's requirements file."
            )

    def _resolve_custom_library(
        self,
        library_name: str,
        source_file: Path,
    ) -> Path | None:
        """Resolve a Library declaration that points to a local file."""

        # Robot library names may use variables or Python module names.
        if contains_variable(library_name):
            return None

        candidate = Path(library_name)

        candidates = []

        if candidate.is_absolute():
            candidates.append(candidate)
        else:
            candidates.append(source_file.parent / candidate)
            candidates.append(self.project_dir / candidate)

        for path in candidates:
            try:
                resolved = path.resolve()
            except (OSError, RuntimeError):
                continue

            if resolved.is_file() and resolved.suffix.lower() == ".py":
                return resolved

        return None

    def _handle_resource_import(
        self,
        statement: Any,
        source_file: Path,
    ) -> None:
        """Record a Resource declaration and recursively scan it."""

        resource_name = str(getattr(statement, "name", "")).strip()

        if not resource_name:
            return

        source = relative_path(source_file, self.project_dir)

        if contains_variable(resource_name):
            key = normalize_name(resource_name)

            entry = self.resources.setdefault(
                key,
                {
                    "reference": resource_name,
                    "resolved_path": None,
                    "sources": [],
                    "status": "dynamic",
                },
            )

            if source not in entry["sources"]:
                entry["sources"].append(source)

            return

        resource_path = Path(resource_name)

        if resource_path.is_absolute():
            candidates = [resource_path]
        else:
            # Robot Resource paths are normally relative to the
            # file declaring the Resource.
            candidates = [
                source_file.parent / resource_path,
                self.project_dir / resource_path,
            ]

        resolved_resource = None

        for candidate in candidates:
            try:
                resolved = candidate.resolve()
            except (OSError, RuntimeError):
                continue

            if resolved.is_file():
                resolved_resource = resolved
                break

        key = normalize_name(resource_name)

        entry = self.resources.setdefault(
            key,
            {
                "reference": resource_name,
                "resolved_path": None,
                "sources": [],
                "status": None,
            },
        )

        if source not in entry["sources"]:
            entry["sources"].append(source)

        if resolved_resource is None:
            entry["status"] = "not_found"
            self.scan_errors.append({
                "file": source,
                "error": f"Resource file not found: {resource_name}",
            })
            return

        entry["resolved_path"] = relative_path(
            resolved_resource,
            self.project_dir,
        )
        entry["status"] = "resolved"

        # Recursively inspect the imported resource.
        if resolved_resource.suffix.lower() in ROBOT_FILE_SUFFIXES:
            self._scan_robot_file(resolved_resource)

    def _build_report(self) -> dict[str, Any]:
        """Build the final JSON report."""

        libraries = list(self.libraries.values())

        builtin = [
            item for item in libraries
            if item["type"] == "builtin"
        ]

        third_party = [
            item for item in libraries
            if item["type"] == "third_party"
        ]

        custom = [
            item for item in libraries
            if item["type"] == "custom"
        ]

        unknown = [
            item for item in libraries
            if item["type"] == "unknown"
        ]

        dynamic = [
            item for item in libraries
            if item["type"] == "dynamic"
        ]

        # Sort source lists and results for stable output.
        for item in libraries:
            item["sources"] = sorted(item["sources"])
            item["notes"] = sorted(set(item["notes"]))

        for item in self.resources.values():
            item["sources"] = sorted(item["sources"])

        return {
            "project_dir": str(self.project_dir),
            "summary": {
                "scanned_files": len(self.scanned_files),
                "libraries": len(libraries),
                "builtin_libraries": len(builtin),
                "third_party_libraries": len(third_party),
                "custom_libraries": len(custom),
                "unknown_libraries": len(unknown),
                "dynamic_libraries": len(dynamic),
                "resources": len(self.resources),
                "scan_errors": len(self.scan_errors),
            },
            "dependencies": {
                "builtin_libraries": sorted(
                    builtin,
                    key=lambda item: item["name"].lower(),
                ),
                "third_party_libraries": sorted(
                    third_party,
                    key=lambda item: item["name"].lower(),
                ),
                "custom_libraries": sorted(
                    custom,
                    key=lambda item: item["name"].lower(),
                ),
                "unknown_libraries": sorted(
                    unknown,
                    key=lambda item: item["name"].lower(),
                ),
                "dynamic_libraries": sorted(
                    dynamic,
                    key=lambda item: item["name"].lower(),
                ),
            },
            "resources": sorted(
                self.resources.values(),
                key=lambda item: item["reference"].lower(),
            ),
            "scan_errors": self.scan_errors,
        }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Scan Robot Framework Library and Resource dependencies."
        )
    )

    parser.add_argument(
        "project_dir",
        help="Robot Framework project directory to scan.",
    )

    args = parser.parse_args()

    project_dir = Path(args.project_dir).expanduser()

    try:
        scanner = DependencyScanner(project_dir)
        report = scanner.scan()

        # Always write the JSON file into the current working directory.
        output_file = Path.cwd() / "dependency_scanner.json"

        with output_file.open("w", encoding="utf-8") as file:
            json.dump(
                report,
                file,
                ensure_ascii=False,
                indent=2,
            )

        print("=" * 60)
        print("Robot Framework Dependency Scanner")
        print("=" * 60)
        print(f"Project: {report['project_dir']}")
        print(f"Scanned files: {report['summary']['scanned_files']}")
        print(f"Built-in libraries: {report['summary']['builtin_libraries']}")
        print(f"Third-party libraries: {report['summary']['third_party_libraries']}")
        print(f"Custom libraries: {report['summary']['custom_libraries']}")
        print(f"Unknown libraries: {report['summary']['unknown_libraries']}")
        print(f"Dynamic libraries: {report['summary']['dynamic_libraries']}")
        print(f"Resources: {report['summary']['resources']}")
        print(f"Scan errors: {report['summary']['scan_errors']}")
        print("-" * 60)
        print(f"JSON report generated: {output_file}")

        if report["summary"]["unknown_libraries"]:
            print(
                "\n[WARNING] Some libraries could not be mapped "
                "to known PyPI packages. Please check the JSON report."
            )

        if report["summary"]["scan_errors"]:
            print(
                "\n[WARNING] Some files or Resource references "
                "could not be scanned. Please check scan_errors."
            )

        return 0

    except (FileNotFoundError, NotADirectoryError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    except Exception as exc:
        print(f"[ERROR] Unexpected error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
