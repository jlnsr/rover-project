start_appium() {
    APPIUM_URL='http://0.0.0.0:4723'

    if [[ $(curl -s "$APPIUM_URL/status" | jq -r '.value.ready') == 'true' ]]; then
        SESSID=$(curl -s -X POST "$APPIUM_URL/session" \
            -H 'Content-Type: application/json' \
            -d "$APPIUM_SESS" | jq -r '.value.sessionId // .sessionId') 
        
        export APPIUM_URL
        export SESSID

        echo -e "This function created the variable(s):\nAPPIUM_URL\nSESSID"
        echo 'You can now run the following command to inspect the source of the current page:'
        echo 'inspect_source'
    else
        echo 'Error: Appium server is not ready. Start appium in the other terminal session.'
    fi
}