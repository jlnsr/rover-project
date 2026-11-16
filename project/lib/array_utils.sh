is_array_var() {
    # determine if the argument is in fact an array variable identifier or not
    declare -p "$1" 2>/dev/null | grep -q 'declare -a'
}
is_in_array() { 
    if [[ "$#" -lt 2 ]]; then
        echo 'Usage: is_in_array <target> <array_name>'
        echo 'Usage: is_in_array <target> "${array_name[@]}"'
        return 1
    fi;

    local target="$1"
    shift

    # 1. given the target and array name
    if [[ "$#" -eq 1 ]] && is_array_var "$1"; then
        local array_name="$1"

        local item
        eval "for item in \"\${${array_name}[@]}\"; do 
            [[ \"\$item\" == \"\$target\" ]] && return 0
        done;"

        return 1
    fi;

    # 2. given the target and expanded array as arguments
    for item in "$@"; do
        [[ "$item" == "$target" ]] && return 0
    done;

    return 1
}
remove_from_array() {
    if [[ "$#" -lt 2 ]]; then
        echo 'Usage: remove_from_array <target> <array_name>'
        return 1
    fi;

    if ! is_array_var "$2"; then
        echo 'Not a valid array variable'
        return 1
    fi;
    
    local target="$1"
    local array_name="$2"

    local -a filtered=()
    
    local item
    # Run the for loop directly inside eval
    eval "for item in \"\${${array_name}[@]}\"; do
        if [[ \"\$item\" != \"\$target\" ]]; then
            filtered+=(\"\$item\")
        fi
    done"

    # Clear original array and re-assign the filtered array atomically
    eval "$array_name=(\"\${filtered[@]}\")"
    return 0
}
reverse_array() {
    if [[ -z "$1" ]] || ! is_array_var "$1"; then
        echo 'Usage: reverse_array <array_name>'
        return 1
    fi;

    local array_var="$1"

    # populate local array with items from target array
    local -a temp=()
    local item
    eval "for item in \"\${${array_var}[@]}\"; do
        temp+=(\"\$item\")
    done;
    "

    # empty target array
    eval "$array_var=()"

    # repopulate target array with its own elements in reverse order
    local j=$((${#temp[@]} - 1))
    while (( j > -1 )); do
        eval "$array_var+=(\"\${temp[${j}]}\")"

        ((j--))
    done;

    return 0
}
peek_stack() {
    if [[ -z "$1" ]]; then
        echo 'Usage: peek_stack <array_variable>'
        return 1
    fi;
    if ! is_array_var "$1"; then
        echo "$1 is not a valid array variable"
        return 1
    fi;

    # check for optional argument
    local pipe_results=0
    if [[ -n "$2" ]]; then
        case "$2" in
            -p|--pipe) 
                pipe_results=1
                ;;
            *)
                echo "Unknown option: $1 ..."
            ;;
        esac
    fi;

    local array_var="$1"

    # get last index
    local -i top_index
    eval "top_index=\$((\${#${array_var}[@]} - 1))"

    # get top element
    local top_element
    eval "top_element=\"\${${array_var}[${top_index}]}\""

    local output="$top_element"

    # control output based on options
    (( pipe_results )) && output+="|${top_index}"
    echo "$output"

    return 0
}
pop_stack() {
    if [[ -z "$1" ]]; then
        echo 'Usage: pop_array <array_variable>'
        return 1
    fi;
    if ! is_array_var "$1"; then
        echo "$1 is not a valid array variable"
        return 1
    fi;

    local array_var="$1"

    # read the output from peek_stack
    IFS='|' read -r top_element top_index <<< "$(peek_stack $array_var --pipe)"
    
    # remove last element from array
    eval "${array_var}=(\"\${${array_var}[@]:0:${top_index}}\")"

    # emit last element to stdout
    echo "$top_element"

    return 0
}
is_empty() {
    if [[ -z "$1" ]]; then
        echo 'Usage: is_empty <array_variable>'
        return 1
    fi;
    if ! is_array_var "$1"; then
        echo "$1 is not a valid array variable"
        return 1
    fi;

    local array_var="$1"
    local -i size
    eval "size=\${#${array_var}[@]}" 

    (( size == 0 ))
}