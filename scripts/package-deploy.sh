#!/usr/bin/env bash
set -euo pipefail

repo_root="$(git rev-parse --show-toplevel)"
cd "$repo_root"

output_dir="$repo_root/dist"
package_name="cybergis-dashboard-deploy"
archive="$output_dir/$package_name.tar.gz"
checksum="$archive.sha256"
file_list="$(mktemp)"
trap 'rm -f "$file_list"' EXIT

mkdir -p "$output_dir"

# Include tracked files and useful untracked files, but exclude every path
# matched by .gitignore even when an old copy is still tracked by Git.
while IFS= read -r -d '' file; do
  if ! git check-ignore --no-index --quiet -- "$file"; then
    printf '%s\0' "$file" >> "$file_list"
  fi
done < <(git ls-files --cached --others --exclude-standard -z)

tar \
  --create \
  --gzip \
  --file "$archive" \
  --null \
  --files-from "$file_list" \
  --transform "s#^#$package_name/#"

(
  cd "$output_dir"
  sha256sum "$(basename "$archive")" > "$(basename "$checksum")"
)

echo "Created: $archive"
echo "Checksum: $checksum"
