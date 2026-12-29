"""Rebuild the packaged node template with Python 3.13 and bpy 5.3.1."""
import importlib.util
from pathlib import Path
import sys
import tempfile

import bpy


def main():
    if bpy.app.version[:2] != (5, 3):
        raise RuntimeError('Build the template with Blender 5.3')
    manifest, = Path(__file__).resolve().parents[1].glob('*/blender_manifest.toml')
    spec = importlib.util.spec_from_file_location('terrain_styles_53', manifest.with_name('__init__.py'))
    addon = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = addon
    spec.loader.exec_module(addon)
    from terrain_styles_53 import template

    tree = template.build()
    assert tree.name == template.GROUP
    with tempfile.TemporaryDirectory(dir=manifest.parent) as temp:
        path = Path(temp) / template.FILE.name
        bpy.data.libraries.write(str(path), {tree}, compress=True)
        path.replace(template.FILE)
    print(template.FILE.name, len(tree.nodes), 'nodes', tree['tsg_template'])


if __name__ == '__main__':
    main()
