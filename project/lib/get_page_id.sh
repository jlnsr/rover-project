get_page_id() {
    # if no source argument, assume source comes from global CURR_SOURCE variable
    # inspect_source to ensure CURR_SOURCE reflects the active page 
    [[ -z "$1" ]] && inspect_source 1>/dev/null
    local source="${1:-$CURR_SOURCE}"
    
    echo "$(python3 lib/generate_page_signature.py "$source")"
}