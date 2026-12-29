import json
import pathlib
import sys
import tomllib
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
GAME = ROOT.parent / "minecraft"
API = "https://api.modrinth.com/v2/version_files"


def lookup(hashes):
    body = json.dumps({"hashes": hashes, "algorithm": "sha512"}).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "mrpack-build/1.0"}
    with urllib.request.urlopen(urllib.request.Request(API, data=body, headers=headers), timeout=60) as r:
        return json.load(r)


def read_index(folder):
    return [(folder, tomllib.loads(f.read_text())) for f in sorted((ROOT / folder / ".index").glob("*.pw.toml"))]


def resolve(entries):
    versions = lookup([e["download"]["hash"] for _, e in entries])
    files, problems = [], []
    for folder, e in entries:
        sha512 = e["download"]["hash"]
        match = next((f for f in versions.get(sha512, {}).get("files", []) if f["hashes"]["sha512"] == sha512), None)
        if match is None:
            problems.append(f"{e['filename']} is not on Modrinth")
            continue
        client_only = folder == "resourcepacks" or e.get("side") == "client"
        files.append({
            "path": f"{folder}/{e['filename']}",
            "hashes": {"sha1": match["hashes"]["sha1"], "sha512": sha512},
            "env": {"client": "required", "server": "unsupported" if client_only else "required"},
            "downloads": [match["url"]],
            "fileSize": match["size"],
        })
    return files, problems


def tree(folder):
    return {f.relative_to(ROOT).as_posix(): f for f in (ROOT / folder).rglob("*") if f.is_file()}


def main():
    manifest = tomllib.loads((ROOT / "modpack.toml").read_text())
    pack, build = manifest["pack"], manifest["build"]
    files, problems = resolve(read_index("mods") + read_index("resourcepacks"))

    overrides = {"config/lizard_core/defaultoptions.txt": ROOT / "defaultoptions.txt"}
    for folder in manifest["sync"]["folders"]:
        overrides |= tree(folder)
    for mod in build["bundled_mods"]:
        jars = list((GAME / "mods").glob(f"{mod}-*.jar"))
        if len(jars) == 1:
            overrides[f"mods/{jars[0].name}"] = jars[0]
        else:
            problems.append(f"expected one {mod} jar, found {len(jars)}")

    for p in problems:
        print("ERROR:", p)
    if problems:
        return 1

    index = {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": pack["version"],
        "name": pack["name"],
        "summary": pack["summary"],
        "files": files,
        "dependencies": manifest["versions"],
    }
    out = ROOT / "dist" / f"{pack['slug']}-{pack['version']}.mrpack"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        contents = {"modrinth.index.json": (json.dumps(index, indent=2) + "\n").encode()}
        contents |= {f"overrides/{name}": path.read_bytes() for name, path in sorted(overrides.items())}
        for name, data in contents.items():
            info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    print(f"{out.name}: {len(files)} downloads, {len(overrides)} overrides, {out.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
