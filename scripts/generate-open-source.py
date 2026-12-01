#!/usr/bin/env python3
"""Generate the open-source components page and CSV from the DirtView HEAD lockfiles."""

import csv
import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_REPO = Path("/workspace/dirtview-master")
OUT_PAGE = ROOT / "legal" / "open-source.mdx"
OUT_CSV = ROOT / "files" / "open-source-components.csv"
EXCLUDED = {"design-system", "tempo", "test-automation", "load-tests", "api-tests"}
LICENSE_NAMES = (
    "MIT",
    "BSD-3-Clause",
    "BSD-2-Clause",
    "Apache-2.0",
    "MPL-2.0",
    "ISC",
    "LGPL/GPL",
    "zlib",
)


def git_show(path):
    return subprocess.check_output(
        ["git", "-C", str(SOURCE_REPO), "show", "HEAD:" + path], text=True
    )


def npm_components():
    lock = json.loads(git_show("backend/package-lock.json"))
    root = lock["packages"][""]
    direct = set(root.get("dependencies", {}))
    rows = []
    for key, data in lock.get("packages", {}).items():
        if not key.startswith("node_modules/") or data.get("dev") is True:
            continue
        name = key.split("node_modules/", 1)[1]
        if name in EXCLUDED:
            continue
        license_value = data.get("license") or "See package"
        rows.append({
            "component": "Backend services (Node.js)",
            "package": name,
            "version": data.get("version", "See package"),
            "license": license_value if license_value.lower() != "license" else "See package",
            "url": "https://www.npmjs.com/package/" + name,
            "direct": "yes" if name in direct else "no",
        })
    return sorted(rows, key=lambda row: row["package"].lower())


def pub_blocks(text):
    blocks = {}
    current = None
    for line in text.splitlines():
        match = re.match(r"^  ([^ :]+):$", line)
        if match:
            current = match.group(1)
            blocks[current] = {}
            continue
        if current is None:
            continue
        match = re.match(r'^    dependency: ["\']?([^"\']+)["\']?$', line)
        if match:
            blocks[current]["dependency"] = match.group(1)
        match = re.match(r'^    source: (.+)$', line)
        if match:
            blocks[current]["source"] = match.group(1).strip('"')
        match = re.match(r'^    version: "?([^"\n]+)"?$', line)
        if match:
            blocks[current]["version"] = match.group(1)
    return blocks


def classify_license(path):
    try:
        text = path.read_text(errors="ignore")
    except OSError:
        return "See package"
    upper = text.upper()
    if "MOZILLA PUBLIC LICENSE" in upper and "2.0" in upper:
        return "MPL-2.0"
    if "APACHE LICENSE" in upper and "2.0" in upper:
        return "Apache-2.0"
    if "GNU LESSER GENERAL PUBLIC LICENSE" in upper or "GNU GENERAL PUBLIC LICENSE" in upper:
        return "LGPL/GPL"
    if "REDISTRIBUTION AND USE IN SOURCE AND BINARY FORMS" in upper:
        if "NEITHER THE NAME" in upper or "THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS" in upper:
            return "BSD-3-Clause"
        return "BSD-2-Clause"
    if "PERMISSION IS HEREBY GRANTED, FREE OF CHARGE" in upper:
        return "MIT"
    if "ISC LICENSE" in upper or "PERMISSION TO USE, COPY, MODIFY" in upper:
        return "ISC"
    if "ZLIB LICENSE" in upper or "THIS SOFTWARE IS PROVIDED 'AS-IS'" in upper:
        return "zlib"
    return "See package"


def pub_components():
    blocks = pub_blocks(git_show("app/pubspec.lock"))
    rows = []
    pub_cache = Path(os.path.expanduser("~/.pub-cache/hosted/pub.dev"))
    flutter_license = Path("/opt/flutter/LICENSE")
    for candidate in (
        Path("/workspace/tools/flutter/LICENSE"),
        Path(os.path.expanduser("~/flutter/LICENSE")),
    ):
        if flutter_license.exists():
            break
        flutter_license = candidate
    for name, data in blocks.items():
        if data.get("dependency") not in {"direct main", "transitive"}:
            continue
        if name in EXCLUDED:
            continue
        version = data.get("version", "See package")
        source = data.get("source", "hosted")
        if source == "sdk":
            license_name = "Flutter SDK, BSD-3-Clause" if flutter_license.exists() else "See package"
            version = "SDK"
            package_url = "https://github.com/flutter/flutter"
        else:
            license_name = classify_license(pub_cache / (name + "-" + version) / "LICENSE")
            package_url = "https://pub.dev/packages/" + name
        rows.append({
            "component": "Mobile and web app (Flutter)",
            "package": name,
            "version": version,
            "license": license_name,
            "url": package_url,
            "direct": "yes" if data.get("dependency") == "direct main" else "no",
        })
    return sorted(rows, key=lambda row: row["package"].lower())


def md_table(rows, include_direct=False):
    header = "| Package | Version | License | Direct dependency |" if include_direct else "| Package | Version | License |"
    divider = "| --- | --- | --- | --- |" if include_direct else "| --- | --- | --- |"
    lines = [header, divider]
    for row in rows:
        package = "[{}]({})".format(row["package"], row["url"])
        if include_direct:
            lines.append("| {} | {} | {} | {} |".format(package, row["version"], row["license"], row["direct"]))
        else:
            lines.append("| {} | {} | {} |".format(package, row["version"], row["license"]))
    return "\n".join(lines)


def main():
    npm = npm_components()
    flutter = pub_components()
    short_sha = subprocess.check_output(["git", "-C", str(SOURCE_REPO), "rev-parse", "--short", "HEAD"], text=True).strip()
    date = dt.date.today().isoformat()
    OUT_PAGE.parent.mkdir(parents=True, exist_ok=True)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["component", "package", "version", "license", "url", "direct"])
        writer.writeheader()
        writer.writerows(flutter + npm)
    page = f'''---
title: "Open-source software"
description: "The open-source components used in DirtView."
icon: "code-branch"
---

<Warning>**Draft for counsel review.** This page is not final. The Software as a Service Agreement controls if anything here conflicts with it.</Warning>

This list identifies open-source components used in DirtView. It was generated from the DirtView source lockfiles at commit `{short_sha}` on {date}. License names come from package metadata when available. The package page is authoritative for the current license text.

Download the full list as [CSV](/files/open-source-components.csv).

## Mobile and web app (Flutter)

### Direct dependencies

{md_table([row for row in flutter if row["direct"] == "yes"])}

<Accordion title="All Flutter packages ({len(flutter)})">

The lockfile does not provide enough information to exclude transitive packages pulled only by development dependencies. All transitive packages in the lockfile are included.

{md_table(flutter)}

</Accordion>

## Backend services (Node.js)

### Direct dependencies

{md_table([row for row in npm if row["direct"] == "yes"])}

<Accordion title="All Node.js packages ({len(npm)})">

{md_table(npm)}

</Accordion>

{{/* CONFIRM: iOS and Android native libraries pulled in by Flutter plugins are covered by those plugins' own notices. Confirm the final notice location before publishing. */}}
'''
    OUT_PAGE.write_text(page)
    print("Flutter packages: {}".format(len(flutter)))
    print("Node.js packages: {}".format(len(npm)))


if __name__ == "__main__":
    main()
