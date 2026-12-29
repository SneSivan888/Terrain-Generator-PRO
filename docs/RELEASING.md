# Publishing the Blender extension

Push extension changes to `main` or merge them there. The **Release Blender extension** workflow checks out the latest main branch, packages the extension and tests each terrain preset with Blender Python 5.3.1 on Linux. Only a passing build can update the version on GitHub and publish an installable ZIP.

- The first release uses the manifest version. Later releases increment the patch number from the latest reachable numeric `vX.Y.Z` tag. To request a higher version, edit the manifest before merging.
- The workflow updates the manifest, both README files and the bundled source snapshot. It commits these changes if needed, pushes the commit and tag together, then creates the GitHub release. The source directory name is retained for existing developer environments.
- GitHub Actions uses its built-in token with repository contents write permission. Keep the workflow on the trusted main branch. The bot's version commit does not trigger a new run.
- Changes outside the add-on directory, such as website screenshots, do not trigger a release. Closely spaced pushes may be combined. If main advances while a build is testing, Git rejects an outdated push.
- To retry, open **Actions → Release Blender extension → Run workflow** and select **main**. A run on an already tagged commit reuses the tag and checks for both assets. A manual run on an untagged commit can publish a new version.
- Download the ZIP named `Terrain_Styles_X.Y.Z_EN.zip` from **Releases**. The GitHub source archives include repository files and are unsuitable for Blender installation.

## Blender repository

The stable repository URL is `https://github.com/SneSivan888/Terrain-Generator-PRO/releases/latest/download/index.json`. Keep the package ID `terrain_styles_53` and the asset name `index.json` stable so existing installations can find updates.

After the ZIP passes the Blender tests, `scripts/build_index.py` runs Blender’s `server-generate` command, checks the package ID, version, byte count and SHA-256 digest, and points the download at the versioned release URL. The workflow publishes both assets together. A cached index still refers to its original ZIP.

To restore a missing index on the latest stable release, run **Actions → Update Blender repository index → Run workflow** on **main**. This job also runs when the index builder changes or a release is published manually. It downloads the existing ZIP because rebuilding can change ZIP timestamps and the digest. It checks an existing index and stops on a mismatch. It never replaces a published ZIP or increments the version.

## What’s new

Include a short English summary of each user-visible change in the add-on commit body. Start each summary on a new line with `Release-note:`. For example, a commit that simplifies the Noise panel could include the following lines.

```text
Release-note: **Noise** now shows only the eight terrain controls shared across presets.
Release-note: Existing scenes retain their dune settings in Geometry Nodes.
```

The release script reads add-on commits since the previous version tag. It uses the subject of any commit without a release note. Keep these summaries in the final commit message when squash merging.

The repository README shows up to five distinct highlights, newest first. The full list appears in GitHub Releases. Each version replaces only the text between the `release-highlights` markers. Keep both markers in the README. Changes to the repository README and images alone do not trigger a new version.

## Geometry Nodes template

The add-on includes a compressed `terrain.blend` built with Blender Python 5.3.1. When changing a graph builder listed in `template.signature()`, run `python -I -B scripts/build_template.py` from the repository root with the same Blender Python package. Include the updated template with the sources. The packaged tests fail if a new terrain has to fall back to the Python builder.

## Local validation

Use a clean checkout and Python 3.13 with `bpy==5.3.1` installed. The preparation step updates versioned files locally. Run the following in Bash from the repository root.

```bash
set -eu
out=$(mktemp -d)
version=$(python scripts/prepare_release.py "$out")
python -I scripts/test_extension.py "$out/Terrain_Styles_${version}_EN.zip"
python -I scripts/build_index.py "$out/Terrain_Styles_${version}_EN.zip" SneSivan888/Terrain-Generator-PRO
```

Local validation does not commit, tag or publish files.
