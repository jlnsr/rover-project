inspect_source() {
    if [[ "$1" =~ ^(-h|--help)$ ]]; then
        echo 'Usage: inspect_source [-p|--preview] [-f|--full_source] [-id|--get_page_id]'
        echo -e "This function creates the variable(s):\nCURR_SOURCE"
        echo 'You can now run the following command to query elements from the current page:'
        echo 'query_element <element_type> [-f|--format] [-fn|--first-n] [--opening-only]'
        return 0
    fi 

    # Process options
    local show_preview=0
    # default slice clause takes entire string
    local preview_slice=":0"
    local get_page_id=0
    while (( $# )); do
        case "$1" in 
            -p|--preview)
                show_preview=1
                # default preview of 200 characters
                preview_slice=":0:200"
                # unless otherwise specified
                if [[ -n "$2" && "$2" =~ ^[0-9]+$ ]]; then 
                    preview_slice=":0:${2}"
                    shift #<--
                fi;
                shift #<--
            ;;
            -f|--full-source)
                show_preview=1
                # slice clause remains as is
                shift
            ;;
            -id|--get-page-id)
                get_page_id=1
                shift
        esac
    done;

    # Get the raw XML source
    CURR_SOURCE=$(curl -s "$APPIUM_URL/session/$SESSID/source" | jq -r '.value')

    # Error
    if [[ -z "$CURR_SOURCE" ]]; then
        echo 'Error: Failed to retrieve source from Appium server.'
        echo 'Make sure that APPIUM_URL and SESSID are set correctly and that the Appium server is running.'
        return 1
    fi

    # Dymamically determine/accumulate output
    # a. Character-delimited output?
    # b. JSON output
    if (( get_page_id )); then
        local page_id="$(get_page_id "$CURR_SOURCE")"
        echo "$page_id"
    fi;

    if (( show_preview )); then
        local content
        # return some or all of the XML source
        eval "content=\"\${CURR_SOURCE${preview_slice}}\""
        echo "$content"
    fi;
    # If the function returns these 2 items (page_id AND content), will splitting on the line-break be an issue?
    # Since, content may contain linebreaks as well?
    # Or, we are gauranteed to safely get both intact data values by splitting on the FIRST linebreak, since page_id will have no line breaks?
    return 0
}