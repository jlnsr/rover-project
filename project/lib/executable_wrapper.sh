#!/usr/bin/env bash

utility=$1
shift
lib_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
 
for script in "$lib_dir"/*.sh; do
    [[ "$script" == "$lib_dir/executable_wrapper.sh" ]] && continue
    source "$script" || exit $?
done

if ! declare -F "$utility" >/dev/null; then
    echo "Unknown utility: $utility" >&2
    exit 127
fi

"$utility" "$@"