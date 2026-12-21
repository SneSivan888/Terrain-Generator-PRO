#!/usr/bin/env bash
# A rebuilt ZIP may have different timestamps. Always index the published bytes.
set -euo pipefail
tag=${1:?Expected a release tag}
[[ $tag =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]
dir=$(mktemp -d)
name="Terrain_Styles_${tag#v}_EN.zip"
gh release download "$tag" --pattern "$name" --dir "$dir"
python -I scripts/build_index.py "$dir/$name" "$GITHUB_REPOSITORY"
gh release view "$tag" --json assets > "$dir/assets.json"
if jq -e 'any(.assets[]; .name == "index.json" and .state == "uploaded")' "$dir/assets.json"; then
  gh release download "$tag" --pattern index.json --dir "$dir/published"
  diff -u <(jq -S . "$dir/published/index.json") <(jq -S . "$dir/index.json")
else
  gh release upload "$tag" "$dir/index.json"
fi
