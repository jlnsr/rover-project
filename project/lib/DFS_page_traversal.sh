#!/usr/bin/env bash

# Navigate to any page as the root page, and run this from there
run_DFS_traversal() {
    # Global state tracking
    declare -a IN_STACK=()
    declare -a FULLY_EXPLORED=()    

    # FOR TESTING PURPOSES
    declare -i TIME=0

    echo 'run_DFS_traversal created the following variables:'
    echo -e "declare -a IN_STACK\ndeclare -a FULLY_EXPLORED"
    echo "TIME"
    echo '...to keep track of pages being explored and already explored pages'

    inspect_source 1>/dev/null

    local root_page_id
    root_page_id=$(python3 lib/generate_page_signature.py "$CURR_SOURCE")

    # Mark root page as currently being explored
    IN_STACK+=("$root_page_id")

    # Gather outgoing edges (links) from the root node
    local -a adj_list_root_page=()
    store_queried_elements 'XCUIElementTypeLink' adj_list_root_page 1>/dev/null

    local link
    for link in "${adj_list_root_page[@]}"; do
        local link_name=$(jq -r '.name' <<< "$link")
        
        # Begin the recursive stack
        DFS_click 'XCUIElementTypeLink' "$link_name" "$root_page_id"
    done

    # Unwind root node state once all child branches finish
    remove_from_array "$root_page_id" IN_STACK
    FULLY_EXPLORED+=("$root_page_id")
    echo "Completed DFS traversal from root page: $root_page_id"
}
DFS_click() {
    # BEGINNING OF: RECURSION BLOCK
    if ((TIME >= 6)); then 
        return
    fi;

    ((TIME++))
    # END OF: RECURSION BLOCK

    local target_ele_type="$1"
    local target_ele_name="$2"
    local prev_page_id="$3"

    # 1. Perform navigation action (if an element was passed)
    if [[ -n "$target_ele_name" ]]; then
        click_element "$target_ele_type" "$target_ele_name" 1>/dev/null
    fi
    # what happens otherwise...?

    # 2. Inspect state at current page
    inspect_source 1>/dev/null
    local curr_page_id
    curr_page_id=$(python3 lib/generate_page_signature.py "$CURR_SOURCE")

    # 3. Handle non-navigating click (still on parent page)
    if [[ -n "$prev_page_id" && "$curr_page_id" == "$prev_page_id" ]]; then
        echo "[DFS] Element click did not change page. Skipping depth exploration."
        return 0
    fi

    # 4. Handle loops or previously visited subtrees
    if is_in_array "$curr_page_id" 'IN_STACK'; then
        echo "[DFS] Cycle detected ($curr_page_id in active stack). Backtracking..."
        go_back 1>/dev/null
        return 0
    fi

    if is_in_array "$curr_page_id" 'FULLY_EXPLORED'; then
        echo "[DFS] Page $curr_page_id already fully explored. Backtracking..."
        go_back 1>/dev/null
        return 0
    fi

    # 5. Push onto active recursion stack
    IN_STACK+=("$curr_page_id")
    echo "[DFS] Entering page: $curr_page_id (Stack Depth: ${#IN_STACK[@]})"

    # 6. Query interactive elements on current page
    ''' ISSUE! '''
    local -a adj_list=()
    store_queried_elements 'XCUIElementTypeButton' 'adj_list' 1>/dev/null

    # 7. Recursively explore each child element
    local child_element
    for child_element in "${adj_list[@]}"; do
        local name="$(jq -r '.name // ""' <<< "${child_element}")"
        local label="$(jq -r '.label // ""' <<< "${child_element}")"

        # DON'T click a back button
        if is_back_button "$name" "$label"; then 
            continue
        fi;

        local type="$(jq -r '.type' <<< "${child_element}")"
        
        DFS_click "$type" "$name" "$curr_page_id"
        
        # Refresh DOM view state after returning to current frame
        inspect_source 1>/dev/null
    done

    # 8. All children explored: mark page as FULLY_EXPLORED and pop from IN_STACK
    FULLY_EXPLORED+=("$curr_page_id")
    
    # Remove from IN_STACK array
    remove_from_array "$curr_page_id" 'IN_STACK'

    echo "[DFS] Completed page: $curr_page_id"

    # 9. Return to predecessor page
    if [[ -n "$prev_page_id" ]]; then
        go_back 1>/dev/null
    fi
}
DFS_iterative() {
    # global state tracking
    declare -a STACK=()
    declare -a EXPLORING=()
    declare -a FULLY_EXPLORED=()

    # BEGINNING OF: From root page
    inspect_source 1>/dev/null

    store_queried_elements 'XCUIElementTypeLink'
    reverse_array queried_elements
    for link in "${queried_elements[@]}"; do
        local link_label="$(jq -r '.label' <<< "$link")"
        STACK+=("XCUIElementTypeLink\t${link_label}")
    done;

    declare prev_page_id=$(python3 lib/generate_page_signature.py "$CURR_SOURCE")
    # END OF: From root page

    while ! is_empty STACK; do
        # 1. get element meta data and click it
        local origin_page_id
        local type
        local name
        IFS="\t" read -r origin_page_id type name <<< "$(pop_stack STACK)"
        click_element "$type" "$name" 1>/dev/null

        # 2. Inspect state at current page
        inspect_source 1>/dev/null
        local curr_page_id
        curr_page_id=$(python3 lib/generate_page_signature.py "$CURR_SOURCE")

        # 3. Handle non-navigating click (still on parent page)
        if [[ -n "$prev_page_id" && "$curr_page_id" == "$prev_page_id" ]]; then
            echo "[DFS] Element click did not change page. Skipping depth exploration."
            # undo state change if any??
            continue
        fi

        # 4. Handle loops or previously visited subtrees
        if is_in_array "$curr_page_id" 'EXPLORING'; then
            echo "[DFS] Cycle detected ($curr_page_id in active stack). Backtracking..."
            go_back 1>/dev/null
            continue
        fi

        if is_in_array "$curr_page_id" 'FULLY_EXPLORED'; then
            echo "[DFS] Page $curr_page_id already fully explored. Backtracking..."
            go_back 1>/dev/null
            continue
        fi

        # 5. Push current page onto list of processing pages
        EXPLORING+=("$curr_page_id")
        echo "[DFS] Entering page: $curr_page_id (Stack Depth: ${#EXPLORING[@]})"

        # store adjacency list in global variable
        store_queried_elements XCUIElementTypeButton 

        # if this page has no outgoing links
        if is_empty queried_elements; then
            remove_from_array "$curr_page_id" 'EXPLORING'
            FULLY_EXPLORED+=("$curr_page_id")
            echo "[DFS] $curr_page_id is a leaf, no children to explore. Backtracking..."

            # a. peek at the next item on the stack to see which page it lives on
            target_page_id="$(peek_stack STACK | jq -r '.origin_page_id')"

            # b. unwind back to that page so we are gauranteed that that element exists on the active page
            while ! is_empty EXPLORING && [[ $curr_page_id != $target_page_id ]]; then
                go_back 1>/dev/null

                curr_page_id="$(get_page_id "$CURR_SOURCE")"
            done;

            # now we have successfully unwinded back to the page on which the next element lives
            continue
        fi; 

        # reverse the adjacency list so that it works with the LIFO stack
        reverse_array queried_elements

        # 6. push all links/buttons to the stack so we can visit them in the next iterations
        for element in "${queried_elements[@]}"; do
            local element_name="$(jq -r '.name // ""' <<< "${element}")"
            local element_label="$(jq -r '.label // ""' <<< "${element}")"

            # DON'T push a back button to the stack
            is_back_button "$element_name" "$element_label" && continue;

            local element_type="$(jq -r '.type' <<< "${element}")"

            # push the element's meta data to the stack
            STACK+=("${curr_page_id}\t${element_type}\t${element_label}")
        done;

        # 7. curr_page_id is now the prev_page_id
        prev_page_id="$curr_page_id"
    done;

    is_empty EXPLORING && return 0;

    # if any pages remain in this list, remove them
    for page in "${EXPLORING[@]}"; do
        echo "$page has been fully explored"
        FULLY_EXPLORED+=("$page")
    done;

    EXPLORING=()
}