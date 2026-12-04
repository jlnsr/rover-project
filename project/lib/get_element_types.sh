get_element_types() {
    local curr_source="$1"
    if [[ -z "$curr_source" ]]; then
        inspect_source >/dev/null || return $?
        curr_source="$CURR_SOURCE"
    fi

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