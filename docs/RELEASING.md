# Publishing the Blender extension

Push extension changes to `main` or merge them there. The **Release Blender extension** workflow checks out the latest main branch, packages the extension and tests each terrain preset with Blender Python 5.3.1 on Linux. Only a passing build can update the version on GitHub and publish an installable ZIP.

- The first release uses the manifest version. Later releases increment the patch number from the latest reachable numeric `vX.Y.Z` tag. To request a higher version, edit the manifest before merging.
- The workflow updates the manifest, both README files and the bundled source snapshot. It commits these changes if needed, pushes the commit and tag together, then creates the GitHub release. The source directory name is retained for existing developer environments.
- GitHub Actions uses its built-in token with repository contents write permission. Keep the workflow on the trusted main branch. The bot's version commit does not trigger a new run.
- Changes outside the add-on directory, such as website screenshots, do not trigger a release. Closely spaced pushes may be combined. If main advances while a build is testing, Git rejects an outdated push.
- To retry, open **Actions → Release Blender extension → Run workflow** and select **main**. A run on an already tagged commit reuses the tag and checks for the asset. A manual run on an untagged commit can publish a new version.
- Download the ZIP named `Terrain_Styles_X.Y.Z_EN.zip` from **Releases**. The GitHub source archives include repository files and are unsuitable for Blender installation.

## Local validation

Use a clean checkout and Python 3.13 with `bpy==5.3.1` installed. The preparation step updates versioned files locally. Run the following in Bash from the repository root.

```bash
set -eu
out=$(mktemp -d)
version=$(python scripts/prepare_release.py "$out")
python -I scripts/test_extension.py "$out/Terrain_Styles_${version}_EN.zip"
```

Local validation does not commit, tag or publish files.
