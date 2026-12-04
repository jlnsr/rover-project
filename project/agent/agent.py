import json
import subprocess
import os
from google import genai

client = genai.Client(http_options={"timeout": 90_000})

MODEL = "gemini-3.5-flash-lite"

base_dir = os.path.dirname(os.path.abspath(__file__))

SYS_PROMPT_PATH = os.path.join(base_dir, "system_prompt.txt")
with open(SYS_PROMPT_PATH, encoding="utf-8") as sys_prompt_file:
    SYSTEM_PROMPT = sys_prompt_file.read()

TOOLSET_PATH = os.path.join(base_dir, "toolset.json")
with open(TOOLSET_PATH, encoding="utf-8") as toolset_file:
    TOOL_SCHEMA = json.load(toolset_file)

INTERACTION_TOOLS = [
    {
        "type": "function",
        "name": tool["name"],
        "description": tool["description"],
        "parameters": tool["input_schema"],
    }
    for tool in TOOL_SCHEMA
]

history = [
    {
        "type": "user_input",
        "content": [
            {
                "type": "text",
                "text": "Begin exhaustive DFS traversal of the Rover app starting from the current screen.",
            }
        ],
    }
]

# task specific state-management infrastructure
visited_pages=set()

def get_lib_abspath():
    # determine the path to lib (utilities dir) from __file__ by traversing up the directory tree
    curr_dir = os.path.dirname(
        os.path.abspath(__file__))
    while os.path.basename(curr_dir) != "rover-project":
        parent_dir = os.path.dirname(curr_dir)
        if parent_dir == curr_dir:
            raise FileNotFoundError("Could not locate rover_project directory")

        curr_dir = parent_dir

    return os.path.join(curr_dir, "project", "lib")

# AGENT ORCHESTRATOR: TOOL DISPATCHER
def execute_tool(tool_name: str, tool_input: dict) -> str:
    # get absolute path to the tools
    lib_utils = get_lib_abspath()
    exec_wrapper = os.path.join(lib_utils, "executable_wrapper.sh")

    # Collect positional arguments and options correctly
    tool_args = []
    if tool_name == "click_element":
        tool_args += [
            tool_input.get("element_type", ""),
            tool_input.get("label_or_name", "")
        ]
    elif tool_name == "inspect_source":
        # request page_id in tool output so we can track visited pages
        tool_args += [ "--get-page-id" ]
        tool_args += [
            "--full-source" if tool_input.get("full_source") else "--preview"
        ]
    # Tool result block
    result = {
        "tool_name": tool_name,
        "tool_input": tool_input,
    }
    # Guard against tool invocation errors
    completed_proc = None
    try:
        completed_proc = subprocess.run(
            [exec_wrapper, tool_name, *tool_args],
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
        # Split only on the first newline so the XML body stays intact
        first_line, _, xml_body = raw_output.partition("\n")
        result["page_id"] = first_line.removeprefix("PAGE_ID:").strip()
        result["xml_source"] = xml_body.strip()
    
    # Define result schema based on success or failure
    result["status"] = "success"
    if completed_proc.returncode != 0:
        result.update({
            "status": "failure",
            "error_message": completed_proc.stderr or completed_proc.stdout,
            "error_code": completed_proc.returncode,
        })

    return json.dumps(result, indent=2)

def context_prune(conversation):
    unpruned_results = []
    for step in reversed(conversation):
        if step.get("type") != "function_result" or step.get("name") != "inspect_source":
            continue
        for result_part in step.get("result", []):
            if result_part.get("type") != "text":
                continue
            result = json.loads(result_part["text"])
            if "xml_source" in result:
                unpruned_results.append(result_part)
                break
        if len(unpruned_results) == 4:
            break

    for result_part in unpruned_results[2:]:
        result = json.loads(result_part["text"])
        del result["xml_source"]
        result_part["text"] = json.dumps(result)

# AGENT ORCHESTRATOR: REACT (Reason + Act) LOOP
MAX_STEPS=20
MAX_SUCCESSFUL_CLICKS = 6
successful_click_count = 0
step_count=0
tool_count={
    "inspect_source":0,
    "click_element":0,
    "go_back":0
}
stop_react_loop = False
current_page_id = None

while step_count < MAX_STEPS:
    print(f"Requesting {MODEL} (step {step_count + 1}/{MAX_STEPS})...", flush=True)
    interaction = client.interactions.create(
        model=MODEL,
        input=history,
        system_instruction=SYSTEM_PROMPT,
        generation_config={"max_output_tokens": 2048},
        tools=INTERACTION_TOOLS,
        store=False,
    )

    steps = interaction.steps or []
    print(f"Received {len(steps)} interaction step(s) from {MODEL}.", flush=True)
    history.extend(step.model_dump() for step in steps)
    function_calls = [step for step in steps if step.type == "function_call"]

    # no tools requested
    if not function_calls:
        print(interaction.output_text or "...")
        break

    # Execute tool requests
    for function_call in function_calls:
        tool_name = function_call.name
        tool_input = function_call.arguments or {}
        print(f"Executing tool: {tool_name}...", flush=True)
        tool_result = json.loads(execute_tool(tool_name, tool_input))
        print(f"Tool finished: {tool_name} ({tool_result['status']}).", flush=True)       
        history.append(
            {
                "type": "function_result",
                "name": tool_name,
                "call_id": function_call.id,
                "result": [
                    {
                        "type": "text",
                        "text": json.dumps(tool_result),
                    }
                ],
            }
        )

        if tool_name == "inspect_source":
            tool_count["inspect_source"] += 1
            # apply pruning
            if (
                tool_count["inspect_source"] >= 4
                and tool_count["inspect_source"] % 2 == 0
            ):
                context_prune(history)
            # safely key into the dictionary to avoid KeyError if "page_id" is missing
            if tool_result.get("page_id"):
                current_page_id = tool_result["page_id"]
                print(f"Current screen PAGE_ID:{current_page_id}", flush=True)

        tool_successful = tool_result["status"] == "success"
        if tool_name in ["click_element", "go_back"] and tool_successful:
            successful_click_count += 1
            current_page_id = None

        # Relay tool failure
        if "error_message" in tool_result:
            print(tool_result["error_message"])

        # BEGINNING OF: applying test controls
        if successful_click_count >= MAX_SUCCESSFUL_CLICKS:
            print("Reached maximum succesful clicks. Stopping the REACT loop.")
            stop_react_loop = True
            break

    if stop_react_loop:
        break
    # END OF: applying test controls

    step_count += 1
    print()
