get_element_types() {
    if [[ -z "$CURR_SOURCE" && -z "$1" ]]; then
        echo "Error: No source provided. Please provide a source string or run INSPECT_SOURCE first."
        return 1
    fi

    # there is either a global source or a source passed as an argument
    local curr_source=${CURR_SOURCE:-$1}

    element_types=()
    local i=1
    while IFS= read -r item; do 
        item="${item##<}"
        element_types+=("$item");
        echo -e "${i}: ${item}"; 
        i=$((i+1))
    done < <(grep -i -o -E '<[a-zA-Z]+' <<< "$curr_source" | sort -u)

    export element_types
    echo -e "\nThis function created the array:\nelement_types"
}