#!/usr/bin/env bash
# fetch.sh <release>: puts that release's seed SQL beside this script, checked
# against the SHA-256 list in the release's manifest.json. Needs curl, jq.
set -euo pipefail
version=${1:?usage: fetch.sh <release, e.g. 0.6.5>}
here=$(cd "$(dirname "$0")" && pwd)
repo=MDMesh-app/MDMesh
manifest=$(curl -fsSL "https://github.com/$repo/releases/download/v$version/manifest.json")
for file in hmdm_init.en.sql post_seed.sql; do
  want=$(jq -er --arg f "install/sql/$file" '.files[$f]' <<<"$manifest")
  curl -fsSL -o "$here/$file.new" "https://raw.githubusercontent.com/$repo/v$version/install/sql/$file"
  echo "$want  $here/$file.new" | sha256sum -c --quiet
  mv "$here/$file.new" "$here/$file"
done
echo "seed SQL of $version; images for values.yaml:"
jq -r '.components.images | to_entries[] | "  \(.key): \(.value)"' <<<"$manifest"
