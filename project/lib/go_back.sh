# ! DIVIDE this function into: 
# 1. search and 
# 2. click (+ validation, fallback logic if no back button found)
go_back() {
    local buttons_on_this_page=()
    store_queried_elements 'XCUIElementTypeButton' 'buttons_on_this_page' 1>/dev/null

    # search for back button in array
    for btn in "${buttons_on_this_page[@]}"; do
        local btn_name=$(jq -r '.name' <<< "$btn")
        local btn_label=$(jq -r '.label' <<< "$btn")
        # check visibility
        local btn_visible=$(jq -r '.visible' <<< "$btn")

        if [[ "$btn_visible" == 'true' ]] && is_back_button "$btn_name" "$btn_label"; then
            # go back to root page
            click_element 'XCUIElementTypeButton' "$btn_name"

            # inspect source to update CURR_SOURCE, so that it reflects the source of the page the back button returned to 
            inspect_source 1>/dev/null
            
            return 0
        fi
    done

    # search links as well???
    # nothing found
    # do something??
    # ...
    return 1
}