"""Generate Blender's extension repository index for one GitHub release."""
import hashlib
from importlib.util import find_spec
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def build_index(archive: Path, repository: str) -> Path:
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        raise ValueError("Expected a GitHub owner/repository")
    # Use the same Blender CLI as the package tests, with no other ZIPs in scope.
    bpy = find_spec("bpy")
    if not bpy or not bpy.origin:
        raise RuntimeError("Install bpy==5.3.1 to build the extension index")
    cli = Path(bpy.origin).parent / "5.3/scripts/addons_core/bl_pkg/cli/blender_ext.py"
    with TemporaryDirectory() as work:
        shutil.copyfile(archive, Path(work) / archive.name)
        subprocess.run([sys.executable, "-I", str(cli), "server-generate", "--repo-dir", work],
                       check=True)
        index = json.loads((Path(work) / "index.json").read_bytes())

    package, = index["data"]
    version = package["version"]
    if (package["id"] != "terrain_styles_53" or not re.fullmatch(r"\d+\.\d+\.\d+", version)
            or archive.name != f"Terrain_Styles_{version}_EN.zip"):
        raise ValueError("The package ID or version does not match the terrain release")
    with archive.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if (package["archive_hash"] != f"sha256:{digest}"
            or package["archive_size"] != archive.stat().st_size):
        raise ValueError("The index does not match the release ZIP")

    # A cached index must still fetch the exact ZIP it describes after a new release.
    package["archive_url"] = f"https://github.com/{repository}/releases/download/v{version}/{archive.name}"
    output = archive.parent / "index.json"
    output.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    return output


if __name__ == "__main__":
    print(build_index(Path(sys.argv[1]), sys.argv[2]))
