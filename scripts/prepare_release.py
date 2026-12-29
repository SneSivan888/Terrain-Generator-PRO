"""Synchronize release metadata and build the installable Blender extension."""
from html import escape
from pathlib import Path
import re
import subprocess
import sys
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
MANIFEST, = ROOT.glob("*/blender_manifest.toml")
ADDON = MANIFEST.parent


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def version_parts(version):
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError(f"Expected a numeric major.minor.patch version, got {version!r}")
    return tuple(map(int, version.split(".")))


def next_version(current, previous, already_tagged):
    version = version_parts(current)
    if not previous or version > version_parts(previous):
        return current
    if already_tagged:
        if current != previous:
            raise ValueError("The tag and manifest versions disagree")
        return current
    major, minor, patch = version_parts(previous)
    return f"{major}.{minor}.{patch + 1}"


def update_text(path, pattern, replacement):
    text = path.read_bytes().decode("utf-8")
    updated, count = re.subn(pattern, lambda _: replacement, text, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"Expected exactly one matching section in {path}")
    path.write_bytes(updated.encode("utf-8"))


def release_highlights(base, tag):
    """Prefer artist-facing release notes over add-on commit subjects."""
    history = git("log", "--no-merges", "-z", "--format=%B",
                  f"{base}..HEAD" if base else "HEAD", "--", ADDON.name)
    highlights = []
    for message in history.split("\0"):
        subject = message.partition("\n")[0].strip()
        if not subject or subject == f"Release {tag}":
            continue
        notes = re.findall(r"^Release-note:[ \t]*(.+)$", message, re.MULTILINE | re.IGNORECASE)
        for note in notes or [subject]:
            note = note.strip()
            if note and note not in highlights:
                highlights.append(note)
    if not highlights:
        highlights.append("No add-on changes were listed for this release.")
    return [f"- {escape(line, quote=False)}" for line in highlights]


def prepare(output):
    tags = git("tag", "--merged", "HEAD", "--sort=-version:refname").splitlines()
    tags = [t for t in tags if re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", t)]
    previous = tags[0] if tags else ""
    retry = bool(previous and git("rev-list", "-1", previous) == git("rev-parse", "HEAD"))
    current = tomllib.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    version = next_version(current, previous[1:], retry)
    tag = f"v{version}"
    update_text(MANIFEST, r'^version = "[^"]+"', f'version = "{version}"')
    update_text(ROOT / "README.md", r"^- Current version: [0-9.]+", f"- Current version: {version}")
    update_text(ADDON / "README.md", r"^# Terrain Styles Generator Pro [0-9.]+",
                f"# Terrain Styles Generator Pro {version}")

    sources = [MANIFEST, *sorted(ADDON.glob("*.py"))]
    snapshot = ADDON / "Source_Code.md"
    blocks = []
    for path in sources:
        lang = "python" if path.suffix == ".py" else "toml"
        blocks.append(f"## {path.name}\n\n```{lang}\n{path.read_text(encoding='utf-8').rstrip()}\n```")
    snapshot.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")

    output.mkdir(parents=True, exist_ok=True)
    with ZipFile(output / f"Terrain_Styles_{version}_EN.zip", "w", ZIP_DEFLATED) as archive:
        for path in [*sources, ADDON / "terrain.blend", ADDON / "LICENSE.txt", ADDON / "README.md", snapshot]:
            archive.write(path, path.name)

    # On a retry, compare with the tag before this one and skip the bot commit.
    base = next((t for t in tags if t != tag), None)
    highlights = release_highlights(base, tag)
    heading = f"## What’s new in {version}"
    url = f"https://github.com/SneSivan888/Terrain-Generator-PRO/releases/tag/{tag}"
    start = "<!-- release-highlights:start -->"
    end = "<!-- release-highlights:end -->"
    section = "\n".join([start, heading, "", *highlights[:5], "",
                         f"[Full release notes]({url})", end])
    update_text(ROOT / "README.md", rf"^{start}[\s\S]*?{end}$", section)
    notes = (f"Install `Terrain_Styles_{version}_EN.zip` in Blender 5.3 using "
             "**Preferences → Add-ons → Install from Disk**.\n\n"
             f"{heading}\n\n" + "\n".join(highlights) + "\n")
    (output / "notes.md").write_text(notes, encoding="utf-8")
    print(version)


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
