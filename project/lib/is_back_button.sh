is_back_button() {
    local name="$1"
    local label="$2"

    # back-button identifying rules defined in array
    local back_patterns=('[Bb]ack' '[Cc]hevron' '[<«‹]')

    local pattern
    for pattern in "${back_patterns[@]}"; do
        if [[ "$name" =~ $pattern || "$label" =~ $pattern ]]; then
            return 0
        fi
    done

    # not a back button
    return 1
}