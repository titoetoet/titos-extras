#!/usr/bin/env python3
"""Builds the catalog: one .tar.gz per pack, and index.json that names them all.

    python3 tools/build.py [OUT_DIR]      # default: dist/
    python3 tools/build.py --check        # only checks the packs (pull requests)

A pack is a folder packs/<kind>/<id>/ holding pack.toml and files/. Its archive holds the
same two (pack.toml, files/…), built the same way every time (sorted, no dates, no owners), so
a pack that didn't change keeps its sha256 and the Kindle sees no update. The rules below are
the ones Titos applies when it installs a pack (crates/ui/src/extras.rs in titoetoet/titos):
a file they leave out here would be left out there too, so it's an error here.
"""

import gzip
import hashlib
import io
import json
import os
import re
import sys
import tarfile
import tomllib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKS = os.path.join(ROOT, "packs")
FORMAT = 1
KINDS = ("themes", "icons", "fonts", "pictures")
LAYOUTS = ("classic", "dashboard", "wibu")
SYSTEM_FONTS = ("noto-sans", "noto-serif", "libertinus", "sf-pro", "segoe-ui")
THEME_SETTINGS = ("layout", "icons", "system-font", "reading-font", "home-picture", "sleep-screen", "dark-mode")
MAX_SIZE = 256 * 1024 * 1024
ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
VERSION = re.compile(r"^[0-9A-Za-z.+-]{1,32}$")
PICTURES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg")
LICENSES = (".txt", ".md")
# SVG that Titos draws as an ink mask: shapes only (docs/icon-packs/wibu-brief.md).
SVG_FORBIDDEN = re.compile(r"<\s*(script|image|foreignObject|text|style)\b|href\s*=\s*[\"'](?!#)|url\(\s*[\"']?(?!#)", re.I)


def is_license(name):
    base = os.path.basename(name).lower()
    return base.endswith(LICENSES) or base in ("license", "ofl")


def allowed(kind, name):
    """The file `name` (relative to files/) may be in a pack of `kind`."""
    parts = name.split("/")
    base = parts[-1].lower()
    ext = os.path.splitext(base)[1]
    if kind == "icons":
        return len(parts) == 1 and ((base.startswith("ui-") and ext == ".svg") or (base.startswith("art-") and ext == ".png") or is_license(name))
    if kind == "fonts":
        return len(parts) <= 2 and (ext in (".ttf", ".otf") or is_license(name))
    picture = len(parts) == 2 and parts[0] in ("home", "sleep") and ext in PICTURES
    if kind == "pictures":
        return picture
    if kind == "themes":
        return (len(parts) == 1 and (base == "theme.toml" or is_license(name))) or picture
    return False


def check_theme(folder, names, all_ids):
    """theme.toml: what Titos' Settings reads (ui::extras::Theme)."""
    path = os.path.join(folder, "files", "theme.toml")
    if "theme.toml" not in names:
        return [f"{folder}/files: a theme needs theme.toml"]
    try:
        with open(path, "rb") as f:
            t = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        return [f"{path}: {e}"]
    errors = []
    for r in t.get("requires", []):
        if r not in all_ids:
            errors.append(f"{path}: requires “{r}”, which isn't a pack here")
    s = t.get("settings", {})
    for k in s:
        if k not in THEME_SETTINGS:
            errors.append(f"{path}: `{k}` isn't a setting a theme sets ({', '.join(THEME_SETTINGS)})")
    if "layout" in s and s["layout"] not in LAYOUTS:
        errors.append(f"{path}: layout is one of {', '.join(LAYOUTS)}")
    if "system-font" in s and s["system-font"] not in SYSTEM_FONTS:
        errors.append(f"{path}: system-font is one of {', '.join(SYSTEM_FONTS)}")
    if "icons" in s and s["icons"] != "default" and s["icons"] not in t.get("requires", []):
        errors.append(f"{path}: icons “{s['icons']}”: put it in `requires` too, so that it's downloaded")
    if "dark-mode" in s and not isinstance(s["dark-mode"], bool):
        errors.append(f"{path}: dark-mode is true or false")
    for key, folder_name, specials in (("home-picture", "home", ("titos:", "none:")), ("sleep-screen", "sleep", ("logo:", "cover:"))):
        v = s.get(key)
        if v is not None and v not in specials and not (v.startswith(folder_name + "/") and v in names):
            errors.append(f"{path}: {key} is {', '.join(specials)} or one of the theme's pictures in {folder_name}/")
    return errors


def files_of(folder):
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for f in sorted(filenames):
            if f.startswith("."):
                continue
            path = os.path.join(dirpath, f)
            if os.path.islink(path):
                raise ValueError(f"{path}: links aren't allowed")
            out.append(os.path.relpath(path, folder).replace(os.sep, "/"))
    return sorted(out)


def check(kind, pack_id, folder):
    """The pack's metadata and files, or a list of what's wrong."""
    errors = []
    meta_path = os.path.join(folder, "pack.toml")
    try:
        with open(meta_path, "rb") as f:
            meta = tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError) as e:
        return None, None, [f"{meta_path}: {e}"]
    if not ID.match(pack_id) or pack_id == "default":
        errors.append(f"{folder}: the folder's name is the pack's id: letters, digits, - and _ only")
    for key in ("name", "version"):
        if not isinstance(meta.get(key), str) or not meta[key].strip():
            errors.append(f"{meta_path}: `{key}` is missing")
    if isinstance(meta.get("version"), str) and not VERSION.match(meta["version"]):
        errors.append(f"{meta_path}: `version` must be like 1.2.0")
    if not meta.get("license"):
        errors.append(f"{meta_path}: `license` is missing: say what allows sharing it")
    files_dir = os.path.join(folder, "files")
    try:
        names = files_of(files_dir)
    except ValueError as e:
        return meta, [], errors + [str(e)]
    if not names:
        errors.append(f"{files_dir}: nothing in it")
    for n in names:
        if not allowed(kind, n):
            errors.append(f"{files_dir}/{n}: not something a pack of {kind} can bring (see CONTRIBUTING.md)")
        elif n.lower().endswith(".svg"):
            with open(os.path.join(files_dir, n), encoding="utf-8", errors="replace") as f:
                m = SVG_FORBIDDEN.search(f.read())
            if m:
                errors.append(f"{files_dir}/{n}: SVG with `{m.group(0)}`: shapes only, no text, pictures, styles or links")
    useful = [n for n in names if not is_license(n)]
    if names and not useful:
        errors.append(f"{files_dir}: only a license")
    total = sum(os.path.getsize(os.path.join(files_dir, n)) for n in names)
    if total > MAX_SIZE:
        errors.append(f"{folder}: bigger than {MAX_SIZE // 1024 // 1024} MB")
    return meta, names, errors


def archive(folder, names):
    """The pack as a .tar.gz, the same bytes for the same files."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as tar:
        def add(arcname, path):
            info = tarfile.TarInfo(arcname)
            info.size = os.path.getsize(path)
            info.mode = 0o644
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            with open(path, "rb") as f:
                tar.addfile(info, f)
        add("pack.toml", os.path.join(folder, "pack.toml"))
        for n in names:
            add("files/" + n, os.path.join(folder, "files", n))
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", compresslevel=9, mtime=0, filename="") as gz:
        gz.write(raw.getvalue())
    return out.getvalue()


def packs():
    for kind in sorted(os.listdir(PACKS)):
        kind_dir = os.path.join(PACKS, kind)
        if kind.startswith(".") or not os.path.isdir(kind_dir):
            continue
        for pack_id in sorted(os.listdir(kind_dir)):
            folder = os.path.join(kind_dir, pack_id)
            if not pack_id.startswith(".") and os.path.isdir(folder):
                yield kind, pack_id, folder


def main(argv):
    only_check = "--check" in argv
    args = [a for a in argv if not a.startswith("--")]
    out = os.path.abspath(args[0]) if args else os.path.join(ROOT, "dist")
    errors, entries, seen = [], [], set()
    all_ids = {pack_id for _, pack_id, _ in packs()}
    for kind, pack_id, folder in packs():
        if kind not in KINDS:
            errors.append(f"packs/{kind}: not a kind Titos knows ({', '.join(KINDS)})")
            continue
        if pack_id in seen:
            errors.append(f"{folder}: another pack has the id {pack_id}")
        seen.add(pack_id)
        meta, names, errs = check(kind, pack_id, folder)
        if kind == "themes" and names is not None:
            errs += check_theme(folder, names, all_ids)
        errors += errs
        if errs or only_check:
            continue
        data = archive(folder, names)
        file_name = f"{kind}-{pack_id}-{meta['version']}.tar.gz"
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, file_name), "wb") as f:
            f.write(data)
        entries.append({
            "id": pack_id,
            "kind": kind,
            "name": meta["name"].strip(),
            "version": meta["version"],
            "description": meta.get("description", ""),
            "author": meta.get("author", ""),
            "license": meta["license"],
            "url": file_name,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "unpacked": sum(os.path.getsize(os.path.join(folder, "files", n)) for n in names),
            "files": len([n for n in names if not is_license(n)]),
            "min_build": int(meta.get("min_build", 0)),
        })
    if errors:
        for e in errors:
            print("error:", os.path.relpath(e, ROOT) if os.path.isabs(e) else e, file=sys.stderr)
        return 1
    if only_check:
        print(f"{len(seen)} packs: fine.")
        return 0
    with open(os.path.join(out, "index.json"), "w") as f:
        json.dump({"format": FORMAT, "packs": entries}, f, ensure_ascii=False, indent=1)
        f.write("\n")
    for e in entries:
        print(f"{e['kind']:9} {e['id']:20} {e['version']:10} {e['size'] / 1e6:6.2f} MB  {e['files']} files")
    print(f"→ {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
