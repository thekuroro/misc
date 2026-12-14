#!/usr/bin/env bash
# Fetch the STM32Cube H5 firmware package at a release tag, with every git
# submodule (including nested ones) checked out at the exact commit the parent
# records.
#
# A plain `git submodule update --depth 1` fails for some submodules (the
# pinned commit is not the tip of the default branch), so each submodule is
# fetched by SHA instead.
#
# Usage: fetch_stm32cube_h5.sh <tag> <destination>
#   e.g. fetch_stm32cube_h5.sh v1.7.0 /root/STM32Cube/Repository/STM32Cube_FW_H5_V1.7.0
#
# The .git directories are removed at the end; the result is a plain source tree.
set -euo pipefail

REF="${1:?usage: $0 <tag> <destination>}"
DEST="${2:?usage: $0 <tag> <destination>}"
REPO="https://github.com/STMicroelectronics/STM32CubeH5.git"

# Fetch every submodule listed in the .gitmodules of the checked-out repo in the
# current directory, then recurse into each one. A .gitmodules entry whose path
# is not a gitlink in this repo is a nested submodule: it belongs to a deeper
# repo and is handled when that repo is populated.
populate() {
    [ -f .gitmodules ] || return 0
    local -A sub_url=()
    local key value name path sha
    while read -r key value; do
        name=${key#submodule.}
        name=${name%.url}
        sub_url[$name]=$value
    done < <(git config -f .gitmodules --get-regexp '^submodule\..*\.url$')

    while read -r key path; do
        name=${key#submodule.}
        name=${name%.path}
        sha=$(git ls-tree HEAD -- "$path" | awk '$2 == "commit" {print $3}')
        [ -n "$sha" ] || continue
        echo "fetch_stm32cube_h5: $path @ ${sha:0:12}"
        mkdir -p "$path"
        (
            cd "$path"
            git init -q
            git remote add origin "${sub_url[$name]}"
            git fetch -q --depth 1 origin "$sha"
            git checkout -q FETCH_HEAD
            populate
        )
    done < <(git config -f .gitmodules --get-regexp '^submodule\..*\.path$')
}

rm -rf "$DEST"
git clone --depth 1 --branch "$REF" "$REPO" "$DEST"
cd "$DEST"
populate

# Every submodule path declared anywhere must now hold files.
while read -r _ path; do
    if [ -z "$(ls -A "$path" 2>/dev/null)" ]; then
        echo "fetch_stm32cube_h5: submodule $path is empty" >&2
        exit 1
    fi
done < <(git config -f .gitmodules --get-regexp '^submodule\..*\.path$')

# Remove every git directory (top level and submodules) and make the tree readable.
find . -name .git -prune -exec rm -rf {} +
chmod -R a+rX .
echo "fetch_stm32cube_h5: done -> $DEST"
