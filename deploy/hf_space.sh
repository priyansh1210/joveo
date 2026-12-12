#!/usr/bin/env bash
# Deploys the current commit to a Hugging Face Docker Space.
# Usage (Git Bash, from the repo):  bash deploy/hf_space.sh <hf-username>/<space-name>
#
# The Space gets one fresh commit, not this repo's history: the tracked files of HEAD, minus the README
# images (Spaces refuse image files outside their large-file storage, and the images are only for GitHub),
# plus deploy/space-readme.md as its README, whose header tells Hugging Face to build the Dockerfile and
# serve port 7860. Untracked files (.env, the assessment files) are never included.
set -euo pipefail
space="${1:?usage: bash deploy/hf_space.sh <hf-username>/<space-name>}"
root="$(git rev-parse --show-toplevel)"
commit="$(git -C "$root" rev-parse --short HEAD)"
if [ -n "$(git -C "$root" status --porcelain --untracked-files=no)" ]; then
  echo "Note: uncommitted changes are not deployed; this pushes commit $commit." >&2
fi

dir="$(mktemp -d)"
trap 'rm -rf "$dir"' EXIT
git -C "$root" archive HEAD | tar -x -C "$dir"
rm -rf "$dir/docs/assets"
sed "s|{{COMMIT}}|$commit|" "$root/deploy/space-readme.md" > "$dir/README.md"

cd "$dir"
git init -q -b main
git add -A
git commit -q -m "Deploy $commit"
git push --force "https://huggingface.co/spaces/$space" main
echo "Pushed $commit. The Space now builds: https://huggingface.co/spaces/$space"
