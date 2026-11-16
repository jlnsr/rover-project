import json
import subprocess
import os
from anthropic import Anthropic

# A. Initialize client-server session to Anthropic servers
client = Anthropic() #<-- authentication by way of API key

# B. Choose model
MODEL=""

# C. Define system prompt
SYSTEM_PROMPT = ""

TOOL_SCHEMA=json.load(open("toolset.json").read())

# D. Agent orchestrator data keeping
messages=[]
# LLM API protocol; begin conversation, otherwise returns 400 Bad Request
messages+=[{
    "role": "user", 
    "content": "Begin exhaustive DFS traversal of the Rover app starting from the current screen."
}]
# task specific state-management infrastructure
visited_pages=set()

# E. Bootstrap Appium automation session (One-time setup)
# setup_session, start_appium, ...

def get_lib_abspath():
    # determine the path to lib (utilities dir) from __file__ by traversing up the directory tree
    curr_dir = os.path.dirname(
        os.path.abspath(__file__))
    while os.path.basename(curr_dir) != "rover_project":
        parent_dir = os.path.dirname(curr_dir)
        if parent_dir == curr_dir:
            raise FileNotFoundError("Could not locate rover_project directory")

        curr_dir = parent_dir

    return os.path.join(curr_dir, "lib")

# AGENT ORCHESTRATOR: TOOL DISPATCHER
'''
Returns a JSON string of the following structure:
{
    "tool_name": str,
    "tool_input": dict,
    "status": "success" | "failure",
    ...
    "output": str
}
'''
def execute_tool(tool_name: str, tool_input: dict) -> str:
    # get absolute path to the tools
    lib_utils = get_lib_abspath()
    script_path = os.path.join(lib_utils, f"{tool_name}.sh")

    # Collect positional arguments and options correctly
    args = []
    if tool_name == "click_element":
        args += [
            tool_input.get("element_type", ""),
            tool_input.get("label_or_name", "")
        ]
    elif tool_name == "inspect_source":
        inputs = [
            tool_input.get("get_page_id"),
            tool_input.get("full_source")
        ]
        options = ["--get-page-id", "--full"]
        
        # Map requested inputs to tool options
        side_effects = False
        for inp, opt in zip(inputs, options):
            if inp is True:
                args += [ opt ]
                side_effects = True

        # If no output was requested from the LLM, explicitly request output from the tool
        # so that we can populate the 'output' field in the tool result schema
        if not side_effects:
            args += [ "--preview" ]
    
    # Tool result block
    result = {
        "tool_name": tool_name,
        "tool_input": tool_input,
    }
    # Guard against tool invocation errors
    completed_proc = None
    try:
        completed_proc = subprocess.run(
            [script_path, *args],
            check=False, # If tool fails, this runtime will capture its stderr/stdout
            capture_output=True,
            text=True)
        # capture_output flag captures stdout in this runtime, text=True decodes bytes to a string
    except Exception as e:
        # explain why tool couldn't be called
        result.update({
            "status": "failure",
            "error_message": str(e),
        })
        return json.dumps(result, indent=2)

    raw_output = completed_proc.stdout
    result["output"] = raw_output
    
    # Process and refine output depending on tool
    if tool_name == "inspect_source":
        if raw_output.startswith("PAGE_ID:"):
            # Split only on the first newline so the XML body stays intact
            first_line, _, xml_body = raw_output.partition("\n")
            result["page_id"] = first_line.removeprefix("PAGE_ID:").strip()
            if xml_body.strip():
                result["xml_source"] = xml_body.strip()
        elif raw_output:
            # Only --preview or --full_source was requested (no PAGE_ID header)
            result["xml_source"] = raw_output
        else:
            # No output flags were passed; CURR_SOURCE was only populated internally
            result["output"] = "CURR_SOURCE populated (no output flags requested)."

    # Define result schema based on success or failure
    result["status"] = "success"
    if completed_proc.returncode != 0:
        result.update({
            "status": "failure",
            "error_message": completed_proc.stderr or completed_proc.stdout,
            "error_code": completed_proc.returncode,
        })

    return json.dumps(result, indent=2)

# AGENT ORCHESTRATOR: CONTEXT PRUNING funtion
# ! NOT DONE
def context_prune(messages=messages):
    # local var 'messages' defaults as an alias to global 'messages' array if no arg passed
    # otherwise, it is an alias to the array passed as an argument

    # search back through previous messages
    # until the previous 4 inspect_source tool calls have been found
    window=[]
    i = -1 # start from the end
    while len(window) < 4:
        msg=messages[i]
        if msg["role"] != "user":
            continue
                
        # Look through Content Block list in 'msg' for any inspect_source tool calls
        for block in msg["content"]:
            # deserialize content/result field
            result_dict = json.loads(block["content"])
            if result_dict["tool_name"] == "inspect_source":
                window += [msg]
                break
        i-=1 # walk back on step at a time
    # Process the first 2 messages in that window
    window.reverse()
    for msg in window[:2]:
        # Loop through any and every inspect_source tool call
        for block in msg["content"]:
            # serialize the content/result field of this Content Block
            result_dict = json.loads(block["content"])
            if result_dict["tool_name"] == "inspect_source":
                # remove key from this object
                del result_dict["xml_source"]
                # re-serialize the updated result/content obj back to the Content Block
                block["content"] = json.dumps(result_dict)

# AGENT ORCHESTRATOR: REACT (Reason + Act) LOOP
MAX_STEPS=10
step_count=0
tool_count={
    "inspect_source":0,
    "click_element":0,
    "go_back":0
}
TC=tool_count

while step_count < MAX_STEPS:
    # SDK API call
    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        messages=messages,
        system=SYSTEM_PROMPT,
        tools=TOOL_SCHEMA
    )

    # Append assistant's reasoning/response to conversation history
    messages.append({"role": "assistant", "content": response.content})

    # End of process
    if response.stop_reason == "end_turn":
        print("...")
        break

    new_msg = {
        "role": "user",
        "content": [] #<-- List of Content Block objects
    }
    # Process Content Blocks
    for block in response.content:
        # process tool requests
        if block.type == "tool_use":
            tool_name = block.name
            tool_input = block.input or {}

            '''
            if tool_name == "inspect_source":
                TC["inspect_source"] += 1
            '''
            
            result = execute_tool(tool_name, tool_input)
            # Append this Content Block to the new message
            new_msg["content"].append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": result,
            })
    messages.append(new_msg)
