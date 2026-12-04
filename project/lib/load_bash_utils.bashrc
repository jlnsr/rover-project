echo 'In manual/pipleline mode, run load_bash_utils to load Bash utilities.'
function load_bash_utils() {
    # one overload of this script is to load just one specific file
    if [[ ! -z "$1" ]]; then
        if [[ ! -f "$1" ]]; then
            echo "Error: Bash utility file '$1' not found."
            return 1
        fi
        source "$1"
        echo "Loaded just: $1"
        return 0
    fi

    FUNCTION_TABLE=()
    for file in ./lib/*.sh; do
        if [[ -f "$file" ]]; then
            # Don't source executable_wrapper, for agent mode only
            [[ "${file##*/}" == "executable_wrapper.sh" ]] && continue
            
            source "$file"; 
            echo "Loaded: $file"

            file="${file##*/}"
            file="${file%.sh}"
            FUNCTION_TABLE+=("${file}")
        fi
    done

    export FUNCTION_TABLE

    echo 'These functions can be found with: declare -F OR function_table OR echo "${FUNCTION_TABLE[@]}"'
}