#!/usr/bin/env python3
"""SuperWiki third-party license compliance checker.

Enforces the red-line policy defined in planning/product/01-license-plan.md:
- Forbids GPL and AGPL dependencies (including PyMuPDF/fitz).
- Flags LGPL dependencies unless explicitly reviewed and allowlisted.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import re
import sys
from dataclasses import dataclass

FORBIDDEN_PACKAGE_NAMES = {
    "pymupdf",
    "fitz",
}

# Packages that are dual-licensed under a permissive license (MIT/Apache/BSD)
# alongside a copyleft option, or explicitly reviewed dynamic LGPL deps.
# Keep this list minimal and justified.
ALLOWLISTED_PACKAGES: dict[str, str] = {
    "superwiki-core": "First-party project package (PolyForm-Noncommercial-1.0.0)",
}

FORBIDDEN_LICENSE_PATTERNS = [
    re.compile(r"\bAGPL\b", re.IGNORECASE),
    re.compile(r"Affero General Public License", re.IGNORECASE),
    re.compile(r"(?<!L)(?<!A)\bGPL\b", re.IGNORECASE),
    re.compile(r"GNU General Public License", re.IGNORECASE),
]

LGPL_PATTERNS = [
    re.compile(r"\bLGPL\b", re.IGNORECASE),
    re.compile(r"Lesser General Public License", re.IGNORECASE),
    re.compile(r"Library General Public License", re.IGNORECASE),
]

PERMISSIVE_INDICATORS = [
    "MIT",
    "Apache",
    "BSD",
    "ISC",
    "PSF",
    "Python Software Foundation",
    "Mozilla Public License",
    "MPL",
    "0BSD",
    "Unlicense",
    "Zlib",
    "HPND",
    "Artistic",
]


@dataclass
class PackageLicenseInfo:
    name: str
    version: str
    license_summary: str
    status: str  # "ok", "warn_lgpl", "violation"
    reason: str = ""


def extract_license_strings(dist: importlib.metadata.Distribution) -> list[str]:
    meta = dist.metadata
    values: list[str] = []

    lic_expr = meta.get("License-Expression")
    if lic_expr:
        values.append(lic_expr.strip())

    lic = meta.get("License")
    if lic and lic.strip() and lic.strip().upper() != "UNKNOWN":
        first_line = lic.strip().splitlines()[0].strip()
        if len(first_line) <= 120:
            values.append(first_line)
        else:
            values.append(first_line[:117] + "...")

    for clf in meta.get_all("Classifier") or []:
        if clf.startswith("License ::"):
            values.append(clf.split("::")[-1].strip())

    # Deduplicate while preserving order
    seen: set[str] = set()
    deduped: list[str] = []
    for v in values:
        if v not in seen:
            seen.add(v)
            deduped.append(v)
    return deduped


def has_permissive_alternative(joined: str) -> bool:
    if " OR " in joined or " or " in joined:
        return any(ind.lower() in joined.lower() for ind in PERMISSIVE_INDICATORS)
    return False


def inspect_installed_packages() -> list[PackageLicenseInfo]:
    results: list[PackageLicenseInfo] = []
    dists = sorted(
        importlib.metadata.distributions(),
        key=lambda d: (d.metadata.get("Name") or "").lower(),
    )

    seen_names: set[str] = set()
    for dist in dists:
        raw_name = dist.metadata.get("Name") or dist.name
        norm_name = raw_name.lower().replace("_", "-")
        if norm_name in seen_names:
            continue
        seen_names.add(norm_name)

        version = dist.version
        lic_strings = extract_license_strings(dist)
        summary = " | ".join(lic_strings) if lic_strings else "UNKNOWN"

        if norm_name in ALLOWLISTED_PACKAGES:
            results.append(
                PackageLicenseInfo(
                    name=raw_name,
                    version=version,
                    license_summary=summary,
                    status="ok",
                    reason=ALLOWLISTED_PACKAGES[norm_name],
                )
            )
            continue

        if norm_name in FORBIDDEN_PACKAGE_NAMES:
            results.append(
                PackageLicenseInfo(
                    name=raw_name,
                    version=version,
                    license_summary=summary,
                    status="violation",
                    reason="Explicitly forbidden package name",
                )
            )
            continue

        joined = " ; ".join(lic_strings)
        is_dual_permissive = has_permissive_alternative(joined)

        if not is_dual_permissive and any(p.search(joined) for p in FORBIDDEN_LICENSE_PATTERNS):
            results.append(
                PackageLicenseInfo(
                    name=raw_name,
                    version=version,
                    license_summary=summary,
                    status="violation",
                    reason="Forbidden GPL/AGPL license detected",
                )
            )
        elif not is_dual_permissive and any(p.search(joined) for p in LGPL_PATTERNS):
            results.append(
                PackageLicenseInfo(
                    name=raw_name,
                    version=version,
                    license_summary=summary,
                    status="warn_lgpl",
                    reason="LGPL detected; requires explicit review before allowlisting",
                )
            )
        else:
            results.append(
                PackageLicenseInfo(
                    name=raw_name,
                    version=version,
                    license_summary=summary,
                    status="ok",
                )
            )

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Check installed Python packages against SuperWiki license policy.")
    parser.add_argument(
        "--fail-on-lgpl",
        action="store_true",
        default=True,
        help="Fail if unreviewed LGPL dependencies are found (default: True).",
    )
    parser.add_argument(
        "--markdown",
        action="store_true",
        help="Print installed package licenses as a Markdown table.",
    )
    args = parser.parse_args()

    results = inspect_installed_packages()
    violations = [r for r in results if r.status == "violation"]
    lgpl_warns = [r for r in results if r.status == "warn_lgpl"]

    if args.markdown:
        print("| 组件 | 版本 | 许可证 | 状态 |")
        print("| --- | --- | --- | --- |")
        for r in results:
            if r.name.lower().replace("_", "-") == "superwiki-core":
                continue
            safe_lic = r.license_summary.replace("|", "/")
            print(f"| `{r.name}` | `{r.version}` | {safe_lic} | {r.status} |")
        print()

    print(f"Scanned {len(results)} installed Python packages.")
    if violations:
        print("\n[FAIL] Forbidden GPL/AGPL dependencies detected:")
        for r in violations:
            print(f"  - {r.name}=={r.version}: {r.license_summary} ({r.reason})")

    if lgpl_warns:
        print("\n[FAIL] Unreviewed LGPL dependencies detected:")
        for r in lgpl_warns:
            print(f"  - {r.name}=={r.version}: {r.license_summary} ({r.reason})")

    if violations or (args.fail_on_lgpl and lgpl_warns):
        return 1

    print("[PASS] All scanned Python dependencies comply with SuperWiki license policy.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
