go_to_child_pages() {
    # get source of current page
    inspect_source

    # store all links on this page
    # ! we're starting from 'More...' page FOR NOW
    store_queried_elements 'XCUIElementTypeLink'

    i=1
    # for now, assume 'queried_elements' is a global array created by 'store_queried_elements'
    for element in "${queried_elements[@]}"; do
        # TEST
        if [[ $i -gt 4 ]]; then break; fi
        
        # read the required attributes form the JSON object
        local type=$(jq -r '.type' <<< "$element")
        local name=$(jq -r '.name' <<< "$element")
        # local label=$(jq -r '.label' <<< "$element")

        click_element "$type" "$name"

        '''
        WAIT FOR QUIESCENCE
        WAIT FOR GPU ANIMATIONS TO COMPLETE
        '''
        
        # inspect source to update CURR_SOURCE
        inspect_source
        
        # go back to predeccesor page
        go_back

        # TEST
        i=$((i+1))
    done
}