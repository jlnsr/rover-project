setup_session() {
    # missing argument
    if [[ -z "$1" ]]; then
        echo "Error: No automation config file specified."
        return 1
    fi
    # path to config file does not exist
    if [[ ! -f "$1" ]]; then 
        echo "Error: Automation config file '$1' not found."
        return 1
    fi

    # Read config data from elements/automation JSON
    JSON_DATA=$(cat "$1")
  
    # config file is empty
    if [[ -z "$JSON_DATA" ]]; then
        echo "Error: Automation config file '$1' is empty."
        return 1
    fi

    APPIUM_SESS=$(echo "$JSON_DATA" | jq -r '.APPIUM_SESSION')
    
    export JSON_DATA
    export APPIUM_SESS
    
    echo -e "This function created the variables:\nJSON_DATA\nAPPIUM_SESS"
}