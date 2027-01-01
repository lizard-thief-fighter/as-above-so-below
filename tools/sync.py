import fnmatch
import json
import pathlib
import shutil
import subprocess
import sys
import tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent
GAME = ROOT.parent / "minecraft"


def copy_folder(name, skip):
    target = ROOT / name
    if target.exists():
        shutil.rmtree(target)
    count = 0
    for source in sorted((GAME / name).rglob("*")):
        if not source.is_file() or any(fnmatch.fnmatch(source.name, s) for s in skip):
            continue
        out = target / source.relative_to(GAME / name)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, out)
        count += 1
    print(f"{name}: {count} files")


def ignored(path):
    return subprocess.run(["git", "check-ignore", "-q", "--no-index", path], cwd=ROOT).returncode == 0


def copy_index(name, bundled):
    target = ROOT / name / ".index"
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    files = {f.name for f in (GAME / name).iterdir() if f.suffix in (".jar", ".zip")}
    known = set()
    for entry in sorted((GAME / name / ".index").glob("*.pw.toml")):
        filename = tomllib.loads(entry.read_text())["filename"]
        if filename in files:
            known.add(filename)
            if not ignored(target / entry.name):
                shutil.copyfile(entry, target / entry.name)
    print(f"{name}: {len(known)} entries")
    return sorted(f for f in files - known if not any(f.startswith(b + "-") for b in bundled))


def main():
    manifest = tomllib.loads((ROOT / "modpack.toml").read_text())
    sync = manifest["sync"]
    for folder in sync["folders"]:
        copy_folder(folder, sync["skip"])

    problems = []
    for folder in ("mods", "resourcepacks"):
        problems += [f"{f} has no index entry" for f in copy_index(folder, manifest["build"]["bundled_mods"])]

    options = (GAME / "options.txt").read_text().splitlines()
    kept = [line for line in options if line.split(":", 1)[0] in sync["options"]]
    (ROOT / "defaultoptions.txt").write_text("\n".join(kept) + "\n")

    components = json.loads((ROOT.parent / "mmc-pack.json").read_text())["components"]
    installed = {c["uid"]: c["version"] for c in components}
    for uid, key in (("net.minecraft", "minecraft"), ("net.neoforged", "neoforge")):
        if installed[uid] != manifest["versions"][key]:
            problems.append(f"{key} is {installed[uid]} in the instance, {manifest['versions'][key]} in modpack.toml")

    for p in problems:
        print("ERROR:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
