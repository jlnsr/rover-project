click_element() {
    if [[ -z "$1" || -z "$2" ]]; then
        echo "Usage: click_element <type> <name_or_label>"
        return 1
    fi

    local element_type="$1"
    local identifier="$2"

    echo "Locating element '$identifier' via predicate..."

    # Use JQ to construct the predicate string, and safely inject element accessibility labels
    # rather than naive string interpolation, which can break if label contains special chars
    # Double-quoted predicate literals allow apostrophes in accessibility labels.
    local request_body
    request_body=$(jq -cn \
        --arg element_type "$element_type" \
        --arg identifier "$identifier" \
        '{
            using: "-ios predicate string",
            value: ("type == \($element_type | tojson) AND (name == \($identifier | tojson) OR label == \($identifier | tojson))")
        }')

    # 1. Locate the element
    local response
    # use iOS predicate string to get XCUITest to locate the element
    response=$(curl -s -X POST "$APPIUM_URL/session/$SESSID/element" \
        -H "Content-Type: application/json" \
        -d "$request_body")

    # Extract W3C / Legacy Element ID
    local element_id
    element_id=$(echo "$response" | jq -r '.value.ELEMENT // .value["element-6066-11e4-a52e-4f735466cecf"] // empty')

    if [[ -z "$element_id" ]]; then
        echo "Error: Could not find element '$identifier'."
        echo "Server response: $(echo "$response" | jq -c .)"
        return 1
    fi

    echo "Found Element ID: $element_id"
    echo "Clicking..."

    # 2. Execute the click
    local click_response
    click_response=$(curl -s -X POST "$APPIUM_URL/session/$SESSID/element/$element_id/click" \
        -H "Content-Type: application/json" \
        -d '{}')

    local status
    status=$(echo "$click_response" | jq -r '.value.error // "success"')

    if [[ "$status" != "success" ]]; then
        echo "Error: Click failed with error: $status" >&2
        echo "$click_response" | jq . >&2
        return 1
    fi

    echo "Successfully clicked '$identifier'."
}