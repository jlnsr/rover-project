query_element() {
  if [[ "$1" == "-h" || "$1" == "--help" ]]; then
    echo 'Usage: query_element <element_type> [-h|--help] [-f|--format] [-o|--opening-only] [-fn|--first-n <n>] [-s|--store-results]'
    return 0
  fi

  if [[ -z "$1" ]]; then
    echo 'No element type specified to the query' >&2
    return 1
  fi

  local element="$1"
  shift 1  # Move past the first positional argument

  local format=0
  local opening_only=0
  local first_n=
  local store_results=0

  # Parse options
  while [[ $# -gt 0 ]]; do
    case "$1" in
      -h|--help)
        echo 'Usage: query_element <element_type> [-h|--help] [-f|--format] [-o|--opening-only] [-fn|--first-n <n>] [-s|--store-results]'
        return 0
        ;;
      -f|--format)
        format=1
        shift 1
        ;;
      -fn|--first-n)
        # make sure this option is accompanied by numeric arg
        if [[ -z "$2" || ! "$2" =~ ^[0-9]+$ ]]; then
          echo 'Error: -fn/--first-n option requires a numeric argument.'
          return 1
        fi

        first_n="$2"
        shift 2
        ;;
      -o|--opening-only)
        opening_only=1
        shift 1
        ;;
      -s|--store-results)
        store_results=1
        shift 1
        ;;
      *)
        echo "Unknown option: $1. Options: -h, -f, -fn <n>, -o, -s, --help, --format, --first-n, --opening-only, --store-results"
        return 1
        ;;
    esac
  done

  inspect_source >/dev/null || return $?

  echo "$CURR_SOURCE" | xmllint --xpath "//$element" - | {
    local i=1
    local pattern="<$element[^>]*>"

    while IFS= read -r match; do
      # Stop if first_n is set and we've reached the limit
      if (( $first_n && $i > $first_n )); then
        break
      fi

      # check if the match is a child of the queried element, not the element itself
      if [[ ! "$match" =~ $pattern ]]; then
        ((! opening_only)) && echo "$match"
        continue
      fi

      local output=""
      if ((format)); then
        output="${i}:\n"
      fi

      printf "%b%s\n" "$output" "$match"
      i=$((i + 1))
    done
  }

  if ((store_results)); then
    store_queried_elements "$element" "" "$CURR_SOURCE"
  fi
}