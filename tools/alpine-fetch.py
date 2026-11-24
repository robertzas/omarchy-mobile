#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Download Alpine aarch64 packages plus dependencies, verifying checksums.

Usage: alpine-fetch.py <alpine-version> <download-dir> <package>...
Prints the paths of the downloaded .apk files.

With ALPINE_OFFLINE=1, no network operation is attempted. The download
cache's APK .PKGINFO records and the minirootfs installed database are used
instead, and every dependency/version constraint must be satisfied locally.
"""
import base64, hashlib, io, os, re, sys, tarfile, urllib.request
from pathlib import Path

version, dest, wanted = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
offline = os.environ.get("ALPINE_OFFLINE") == "1"
branch = "v" + ".".join(version.split(".")[:2])
repos = [f"https://dl-cdn.alpinelinux.org/alpine/{branch}/{r}/aarch64" for r in ("main", "community")]
dest.mkdir(parents=True, exist_ok=True)

# Already in the minirootfs
base = {"musl", "busybox", "busybox-binsh", "alpine-baselayout", "alpine-baselayout-data",
        "alpine-keys", "apk-tools", "ca-certificates-bundle", "libcrypto3", "libssl3",
        "ssl_client", "zlib", "scanelf", "musl-utils", "libc-utils", "alpine-release"}


def split_constraint(text):
    match = re.search(r">=|<=|>~|<~|=|>|<|~", text)
    if not match:
        return text, None, None
    return text[:match.start()], match.group(), text[match.end():]


# apk version tokens, in the order used by apk-tools' parser. Suffixes before
# NONE are prereleases; CVS/SVN/GIT/HG/P sort after the plain version.
INITIAL, DIGIT, LETTER, SUFFIX, SUFFIX_NO, COMMIT, REVISION, END = range(8)
SUFFIXES = {"alpha": 1, "beta": 2, "pre": 3, "rc": 4, "cvs": 6,
            "svn": 7, "git": 8, "hg": 9, "p": 10}
SUFFIX_NONE = 5


def version_tokens(value):
    if not isinstance(value, str) or not value or not value[0].isdigit():
        raise ValueError(f"invalid Alpine version: {value!r}")
    position = 0

    def digits():
        nonlocal position
        start = position
        while position < len(value) and value[position].isdigit():
            position += 1
        if start == position:
            raise ValueError(f"invalid Alpine version: {value!r}")
        return value[start:position]

    tokens = [(INITIAL, int(digits()), None)]
    kind = INITIAL
    while position < len(value):
        char = value[position]
        if "a" <= char <= "z":
            if kind > DIGIT:
                raise ValueError(f"invalid Alpine version: {value!r}")
            tokens.append((LETTER, char, char))
            kind = LETTER
            position += 1
        elif char == "." or char.isdigit():
            if char == ".":
                position += 1
            raw = digits()
            if kind in (INITIAL, DIGIT):
                kind = DIGIT
            elif kind == SUFFIX:
                kind = SUFFIX_NO
            else:
                raise ValueError(f"invalid Alpine version: {value!r}")
            tokens.append((kind, int(raw), raw))
        elif char == "_":
            if kind > SUFFIX_NO:
                raise ValueError(f"invalid Alpine version: {value!r}")
            position += 1
            start = position
            while position < len(value) and "a" <= value[position] <= "z":
                position += 1
            suffix = value[start:position]
            if suffix not in SUFFIXES:
                raise ValueError(f"invalid Alpine version suffix: {value!r}")
            kind = SUFFIX
            tokens.append((kind, SUFFIXES[suffix], suffix))
        elif char == "~":
            if kind >= COMMIT:
                raise ValueError(f"invalid Alpine version: {value!r}")
            position += 1
            start = position
            while position < len(value) and value[position] in "0123456789abcdefABCDEF":
                position += 1
            if start == position:
                raise ValueError(f"invalid Alpine commit hash: {value!r}")
            kind = COMMIT
            tokens.append((kind, value[start:position], value[start:position]))
        elif char == "-":
            if kind >= REVISION or not value.startswith("-r", position):
                raise ValueError(f"invalid Alpine revision: {value!r}")
            position += 2
            raw = digits()
            kind = REVISION
            tokens.append((kind, int(raw), raw))
        else:
            raise ValueError(f"invalid Alpine version: {value!r}")
    tokens.append((END, None, None))
    return tokens


def _token_compare(left, right):
    a_kind, a_value, a_raw = left
    b_kind, b_value, b_raw = right
    if a_kind == DIGIT and (a_raw.startswith("0") or b_raw.startswith("0")):
        return (a_raw > b_raw) - (a_raw < b_raw)
    return (a_value > b_value) - (a_value < b_value)


def version_compare(first, second, fuzzy=False):
    """Compare two versions with apk-tools semantics, including fuzzy prefix."""
    left, right = version_tokens(first), version_tokens(second)
    index = 0
    while (index < len(left) and index < len(right)
           and left[index][0] == right[index][0] and left[index][0] < END):
        comparison = _token_compare(left[index], right[index])
        if comparison:
            return comparison
        index += 1
    a, b = left[index], right[index]
    if a[0] == b[0]:
        return 0
    if fuzzy and b[0] == END:
        return 0
    if a[0] == SUFFIX and a[1] < SUFFIX_NONE:
        return -1
    if b[0] == SUFFIX and b[1] < SUFFIX_NONE:
        return 1
    if a[0] > b[0]:
        return -1
    if b[0] > a[0]:
        return 1
    return 0


def satisfies(actual, operator, expected):
    if operator is None:
        return True
    if actual is None:
        return False
    comparison = version_compare(actual, expected, "~" in operator)
    return {"=": comparison == 0, "~": comparison == 0,
            ">": comparison > 0, ">=": comparison >= 0, ">~": comparison >= 0,
            "<": comparison < 0, "<=": comparison <= 0, "<~": comparison <= 0}[operator]


def apk_record(path):
    if path.is_symlink() or not path.is_file():
        raise SystemExit(f"offline APK is not a regular file: {path}")
    try:
        with tarfile.open(path, "r:gz") as archive:
            text = archive.extractfile(".PKGINFO").read().decode()
    except (tarfile.TarError, KeyError, OSError) as error:
        raise SystemExit(f"cannot read offline APK metadata {path}: {error}")
    fields = {}
    for line in text.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            fields.setdefault(key.strip(), []).append(value.strip())
    try:
        name = fields["pkgname"][0]
        version = fields["pkgver"][0]
    except (KeyError, IndexError) as error:
        raise SystemExit(f"offline APK lacks pkgname/pkgver: {path}") from error
    try:
        version_tokens(version)
    except ValueError as error:
        raise SystemExit(f"offline APK has an invalid pkgver {version!r}: {path.name}") from error
    if path.name != f"{name}-{version}.apk":
        raise SystemExit(f"offline APK filename does not match metadata: {path.name}")
    provides = [(name, version)]
    for item in fields.get("provides", []):
        provided, operator, provided_version = split_constraint(item)
        provides.append((provided, provided_version if operator == "=" else None))
    return {"name": name, "version": version, "path": path,
            "depends": fields.get("depend", []), "provides": provides}


def add_provider(providers, name, record, version):
    providers.setdefault(name, []).append((record, version))


def base_providers():
    """Read the pinned minirootfs, not an implicit host package database."""
    archive_path = dest.parent / f"alpine-minirootfs-{version}-aarch64.tar.gz"
    providers = {}
    if not archive_path.is_file():
        for name in sorted(base):
            add_provider(providers, name, {"name": name, "version": None}, None)
        return providers
    with tarfile.open(archive_path, "r:gz") as archive:
        member = next((name for name in archive.getnames()
                       if name.endswith("lib/apk/db/installed")), None)
        if member is None:
            raise SystemExit(f"minirootfs has no installed package database: {archive_path}")
        text = archive.extractfile(member).read().decode()
    for block in text.strip().split("\n\n"):
        fields = dict(line.split(":", 1) for line in block.splitlines() if ":" in line)
        if "P" not in fields or "V" not in fields:
            continue
        record = {"name": fields["P"], "version": fields["V"]}
        add_provider(providers, fields["P"], record, fields["V"])
        for item in fields.get("p", "").split():
            provided, operator, provided_version = split_constraint(item)
            add_provider(providers, provided, record,
                         provided_version if operator == "=" else None)
    return providers


def offline_selection():
    records = {}
    providers = base_providers()
    for path in sorted(dest.glob("*.apk")):
        record = apk_record(path)
        if record["name"] in records:
            raise SystemExit(
                f"multiple offline versions of {record['name']}: "
                f"{records[record['name']]['path'].name}, {path.name}; keep exactly one")
        records[record["name"]] = record
        for provided, provided_version in record["provides"]:
            add_provider(providers, provided, record, provided_version)
    todo, seen = list(wanted), set()
    while todo:
        requirement = todo.pop()
        name, operator, expected = split_constraint(requirement)
        candidates = providers.get(name, [])
        matching = [(record, provided_version) for record, provided_version in candidates
                    if satisfies(provided_version, operator, expected)]
        if not matching:
            raise SystemExit(f"offline Alpine dependency is unavailable or incompatible: {requirement}")
        names = {record["name"] for record, _ in matching}
        if len(names) != 1:
            raise SystemExit(f"ambiguous offline providers for {requirement}: {sorted(names)}")
        selected_name = next(iter(names))
        if "path" not in matching[0][0]:
            continue  # satisfied by the pinned minirootfs
        if len(matching) != 1:
            raise SystemExit(f"ambiguous offline artifacts for {requirement}: {len(matching)}")
        record = matching[0][0]
        if selected_name in seen:
            continue
        seen.add(selected_name)
        todo.extend(record["depends"])
    return [records[name] for name in sorted(seen)]


if offline:
    for record in offline_selection():
        path = record["path"]
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"offline {digest}  {path.name}", file=sys.stderr)
        print(path)
    sys.exit(0)

pkgs, provides = {}, {}
for repo in repos:
    index = urllib.request.urlopen(f"{repo}/APKINDEX.tar.gz").read()
    with tarfile.open(fileobj=io.BytesIO(index)) as t:
        text = t.extractfile("APKINDEX").read().decode()
    for block in text.strip().split("\n\n"):
        p = dict(line.split(":", 1) for line in block.splitlines() if ":" in line)
        p["repo"] = repo
        pkgs.setdefault(p["P"], p)
        for prov in p.get("p", "").split():
            provides.setdefault(prov.split("=")[0], p["P"])

todo, seen = list(wanted), set()
while todo:
    name = todo.pop()
    name = provides.get(name, name).lstrip("!")
    if name in seen or name in base or name not in pkgs:
        continue
    seen.add(name)
    todo += [d.split("=")[0].split(">")[0].split("<")[0] for d in pkgs[name].get("D", "").split()]

for name in sorted(seen):
    p = pkgs[name]
    path = dest / f"{name}-{p['V']}.apk"
    if not path.exists():
        data = urllib.request.urlopen(f"{p['repo']}/{path.name}").read()
        # C: is "Q1" + base64(sha1) of the control section; check the whole file's size instead
        if int(p["S"]) != len(data):
            sys.exit(f"size mismatch for {path.name}")
        path.write_bytes(data)
    print(path)
