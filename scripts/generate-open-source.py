#!/usr/bin/env python3
"""Generate the open-source components page and CSV from the DirtView HEAD lockfiles."""

import csv
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE_REPO = Path("/workspace/dirtview-master")
OUT_PAGE = ROOT / "legal" / "open-source.mdx"
OUT_CSV = ROOT / "files" / "open-source-components.csv"
CACHE_PATH = ROOT / "scripts" / "native-license-cache.json"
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


def load_native_cache():
    try:
        return json.loads(CACHE_PATH.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def save_native_cache(cache):
    CACHE_PATH.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n")


def fetch_bytes(url):
    request = urllib.request.Request(url, headers={"User-Agent": "DirtView open-source generator"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read()


def cached_license(cache, key, urls, fallback_url, parser):
    if key in cache:
        return cache[key]
    result = {"license": "Unknown", "url": fallback_url}
    for url in urls:
        try:
            result = parser(fetch_bytes(url))
            break
        except (OSError, urllib.error.URLError, ET.ParseError, ValueError):
            continue
    cache[key] = result
    return result


def pod_components(cache, flutter_names):
    rows = {}
    for line in git_show("app/ios/Podfile.lock").splitlines():
        match = re.match(r"^  - ([^ (]+)(?:/[^ (]+)* \(([^)]+)\):?$", line)
        if not match:
            continue
        name, version = match.groups()
        name = name.split("/", 1)[0]
        if name == "Flutter" or name in flutter_names:
            continue
        rows.setdefault(name, version)

    result = []
    for name, version in sorted(rows.items(), key=lambda item: (item[0].lower(), item[1])):
        digest = hashlib.md5(name.encode()).hexdigest()
        spec_url = "https://cdn.cocoapods.org/Specs/{}/{}/{}/{}/{}/{}.podspec.json".format(
            digest[0], digest[1], digest[2], name, version, name
        )
        fallback_url = "https://cocoapods.org/pods/{}".format(name)

        def parse_spec(data):
            spec = json.loads(data)
            license_value = spec.get("license", "Unknown")
            if isinstance(license_value, dict):
                license_value = license_value.get("type", "Unknown")
            return {"license": license_value or "Unknown", "url": spec.get("homepage") or fallback_url}

        license_data = cached_license(
            cache, "ios:{}:{}".format(name, version), [spec_url], fallback_url, parse_spec
        )
        result.append({
            "component": "ios-native",
            "package": name,
            "version": version,
            "license": license_data["license"],
            "url": license_data["url"],
            "direct": "",
        })
    return result


COORDINATE_RE = re.compile(
    r"^\s*(implementation|api|coreLibraryDesugaring)\s*(?:\(\s*)?[\"']"
    r"([A-Za-z0-9_.-]+):([A-Za-z0-9_.-]+):([^\"'\s$}]+)[\"']"
)


def literal_android_coordinates(text, include_core=False):
    coordinates = []
    for line in text.splitlines():
        match = COORDINATE_RE.match(line)
        if not match:
            continue
        configuration, group, artifact, version = match.groups()
        allowed = {"implementation", "api"}
        if include_core:
            allowed.add("coreLibraryDesugaring")
        if configuration not in allowed:
            continue
        if group.startswith("androidx.test"):
            continue
        coordinates.append((group, artifact, version))
    return coordinates


def android_components(cache, flutter_blocks):
    declarations = {}
    for coordinate in literal_android_coordinates(
        git_show("app/android/app/build.gradle.kts"), include_core=True
    ):
        declarations.setdefault(coordinate, set()).add("DirtView")

    pub_cache = Path(os.path.expanduser("~/.pub-cache/hosted/pub.dev"))
    for name, data in flutter_blocks.items():
        version = data.get("version")
        if not version:
            continue
        plugin_dir = pub_cache / (name + "-" + version) / "android"
        gradle_files = [plugin_dir / "build.gradle", plugin_dir / "build.gradle.kts"]
        existing = next((path for path in gradle_files if path.exists()), None)
        if existing is None:
            continue
        for coordinate in literal_android_coordinates(existing.read_text(errors="ignore")):
            declarations.setdefault(coordinate, set()).add(name)

    result = []
    for (group, artifact, version), declared_by in sorted(
        declarations.items(), key=lambda item: (item[0][0].lower(), item[0][1].lower(), item[0][2])
    ):
        path = "{}/{}/{}/{}-{}.pom".format(group.replace(".", "/"), artifact, version, artifact, version)
        urls = ["https://dl.google.com/android/maven2/" + path, "https://repo1.maven.org/maven2/" + path]
        fallback_url = "https://mvnrepository.com/artifact/{}/{}/{}".format(group, artifact, version)

        def parse_pom(data):
            root = ET.fromstring(data)
            names = []
            for licenses in root.iter():
                if licenses.tag.rsplit("}", 1)[-1] != "licenses":
                    continue
                for license_node in licenses:
                    if license_node.tag.rsplit("}", 1)[-1] != "license":
                        continue
                    for node in license_node:
                        if node.tag.rsplit("}", 1)[-1] == "name" and node.text and node.text.strip():
                            names.append(node.text.strip())
            return {"license": names[0] if names else "Unknown", "url": fallback_url}

        license_data = cached_license(
            cache,
            "android:{}:{}:{}".format(group, artifact, version),
            urls,
            fallback_url,
            parse_pom,
        )
        result.append({
            "component": "android-native",
            "package": group + ":" + artifact,
            "version": version,
            "license": license_data["license"],
            "url": license_data["url"],
            "direct": ", ".join(sorted(declared_by)),
        })
    return result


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


def native_table(rows, android=False):
    if android:
        lines = ["| Library | Version | License | Declared by |", "| --- | --- | --- | --- |"]
        for row in rows:
            lines.append("| [{}]({}) | {} | {} | {} |".format(
                row["package"], row["url"], row["version"], row["license"], row["direct"]
            ))
    else:
        lines = ["| Library | Version | License |", "| --- | --- | --- |"]
        for row in rows:
            lines.append("| [{}]({}) | {} | {} |".format(
                row["package"], row["url"], row["version"], row["license"]
            ))
    return "\n".join(lines)


def main():
    npm = npm_components()
    flutter = pub_components()
    native_cache = load_native_cache()
    pub_lock = pub_blocks(git_show("app/pubspec.lock"))
    ios = pod_components(native_cache, set(pub_lock))
    android = android_components(native_cache, pub_lock)
    save_native_cache(native_cache)
    short_sha = subprocess.check_output(["git", "-C", str(SOURCE_REPO), "rev-parse", "--short", "HEAD"], text=True).strip()
    date = dt.date.today().isoformat()
    OUT_PAGE.parent.mkdir(parents=True, exist_ok=True)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with OUT_CSV.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["component", "package", "version", "license", "url", "direct"])
        writer.writeheader()
        writer.writerows(flutter + npm + ios + android)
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

## iOS and Android native libraries

The Flutter packages above include native code for iOS and Android. The native libraries they bring in are listed here, and their notices are on this page.

### iOS (CocoaPods)

<Accordion title="All iOS libraries ({len(ios)})">

{native_table(ios)}

</Accordion>

### Android

Android libraries declared by DirtView and by the Flutter plugins above. Libraries resolved at build time through version catalogs or BOMs (for example Firebase) are covered by the notice of the plugin that brings them in.

<Accordion title="All Android libraries ({len(android)})">

{native_table(android, android=True)}

</Accordion>
'''
    OUT_PAGE.write_text(page)
    print("Flutter packages: {}".format(len(flutter)))
    print("Node.js packages: {}".format(len(npm)))
    print("iOS native libraries: {}".format(len(ios)))
    print("Android native libraries: {}".format(len(android)))


if __name__ == "__main__":
    main()
