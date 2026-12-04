store_queried_elements() {
    local element="$1"
    
    if [[ -z "$element" ]]; then
        echo "Error: Element type required (e.g., XCUIElementTypeButton)" >&2
        return 1
    fi   

    # Determine target array name: use $2 if provided, otherwise default to "queried_elements"
    local target_var_name="${2:-queried_elements}"
    local source="${3:-}"
    if [[ -z "$source" ]]; then
        inspect_source >/dev/null || return $?
        source="$CURR_SOURCE"
    fi

    # Store results of query in temporary array
    local temp_results=()

    # Read line-by-line into Bash array
    while IFS= read -r line; do
        [[ -n "$line" ]] && temp_results+=("$line")
    done < <(echo "$source" | python3 -c '
        import sys, json, xml.etree.ElementTree as ET

        element_type = sys.argv[1]
        try:
            tree = ET.fromstring(sys.stdin.read())
            for elem in tree.iter(element_type):
                print(json.dumps(elem.attrib))
        except Exception as e:
            sys.exit(1)
    ' "$element")

    # Reset or clear the target array before populating
    eval "$target_var_name=()"

    # Assign elements to the target variable dynamically
    for item in "${temp_results[@]}"; do
        eval "$target_var_name+=(\"\$item\")"
    done
    
    echo -e "\nThis function created the array with ${#temp_results[@]} items:"
}