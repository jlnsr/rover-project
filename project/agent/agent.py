import json
import subprocess
import os
import sys
from time import sleep
from google import genai
from data_models.stack_frame import StackFrame
from data_models.ui_action import UIAction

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

ACTION_INVENTORY_SCHEMA = {
    "type": "object",
    "properties": {
        "pending_actions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "element_type": {"type": "string"},
                    "identifier": {"type": "string"},
                    "label": {"type": "string"},
                },
                "required": ["element_type", "identifier", "label"],
            },
        },
    },
    "required": ["pending_actions"],
}

BACKTRACK_CANDIDATES_SCHEMA = {
    "type": "object",
    "properties": {
        "candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "element_type": {"type": "string"},
                    "identifier": {"type": "string"},
                    "label": {"type": "string"},
                },
                "required": ["element_type", "identifier", "label"],
            },
        },
    },
    "required": ["candidates"],
}

history = [
    {
        "type": "user_input",
        "content": [
            {
                "type": "text",
                "text": "Begin exhaustive DFS traversal of the Rover\
                app starting from the current screen.",
            }
        ],
    }
]

# task specific state-management infrastructure
exploring={}
fully_explored={}
stack_frames=[]
page_sources={}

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

def get_inventory(page_id, xml_source, in_main_loop=True):
    history.append(
        {
            "type": "user_input",
            "content": [
                {
                    "type": "text",
                    "text": (
                        "Decision mode: continue. Return the eligible pending actions "
                        "for this page using the required JSON response format.\n"
                        f"Page ID: {page_id}\n"
                        f"XML source:\n{xml_source}"
                    ),
                }
            ],
        }
    )
    interaction = client.interactions.create(
        model=MODEL,
        input=history,
        system_instruction=SYSTEM_PROMPT,
        generation_config={"max_output_tokens": 2048},
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": ACTION_INVENTORY_SCHEMA,
        },
        store=False,
    )
    if not in_main_loop and not interaction.output_text:
        raise ValueError("The LLM returned no action inventory for the root page.")
    # what if we ARE in the main loop and the LLM doesn't return a list
    action_inventory = json.loads(interaction.output_text)
    return [
        UIAction(**action) for action in
        action_inventory["pending_actions"]
    ]

def get_backtrack_candidates(page_id, page_source, target_page_id, target_page_source, attempted_actions=()):
    attempted_text = "\n".join(
        f"- {action.element_type}: {action.label or action.identifier}"
        for action in attempted_actions
    ) or "(none)"
    prompt = (
        "Decision mode: backtrack. Return a ranked list of candidate UI actions "
        "for the CURRENT page, best candidate first, that may navigate toward "
        "the TARGET page. Do not execute actions. Return an empty candidates "
        "list if no suitable action is visible.\n"
        f"Current page ID: {page_id}\n"
        f"Target page ID: {target_page_id}\n"
        f"Actions already attempted on the current page: {attempted_text}\n"
        f"Current page XML:\n{page_source}\n"
        f"Target page XML:\n{target_page_source}"
    )
    interaction = client.interactions.create(
        model=MODEL,
        input=[
            {
                "type": "user_input",
                "content": [{"type": "text", "text": prompt}],
            }
        ],
        system_instruction=SYSTEM_PROMPT,
        generation_config={"max_output_tokens": 2048},
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": BACKTRACK_CANDIDATES_SCHEMA,
        },
        store=False,
    )
    if not interaction.output_text:
        print("The LLM returned no backtracking candidate response.")
        return []

    try:
        payload = json.loads(interaction.output_text)
    except json.JSONDecodeError as error:
        print(f"Invalid JSON in backtracking response: {error}")
        return []

    if not isinstance(payload, dict) or not isinstance(payload.get("candidates"), list):
        print("Backtracking response must contain a candidates list.")
        return []

    candidates = []
    for candidate in payload["candidates"]:
        if not isinstance(candidate, dict):
            print("Ignoring malformed backtracking candidate.")
            continue
        if not all(
            isinstance(candidate.get(field), str)
            for field in ("element_type", "identifier", "label")
        ):
            print("Ignoring backtracking candidate with invalid fields.")
            continue
        candidates.append(UIAction(**candidate)) #<--
    return candidates

def inspect_current_page():
    result = json.loads(execute_tool("inspect_source", {"full_source": True}))
    if result.get("status") != "success":
        print(result.get("error_message", "Page inspection failed during backtracking."))
        return None
    page_id = result.get("page_id")
    page_source = result.get("xml_source")
    if not page_id or not page_source:
        print("Page inspection did not return a page ID and XML source.")
        return None
    page_sources[page_id] = page_source
    return page_id, page_source

def execute_backtrack_action(action):
    result = json.loads(
        execute_tool(
            "click_element",
            {
                "element_type": action.element_type,
                "label_or_name": action.label or action.identifier,
            },
        )
    )
    if result.get("status") != "success":
        print(result.get("error_message", "Backtracking click failed."))
    return inspect_current_page()

def bounded_search(
    origin_page_id,
    origin_page_source,
    target_page_id,
    target_page_source,
    max_steps=3,
    additional_target_ids=(),
):
    curr_page_id = origin_page_id
    curr_source = origin_page_source
    targets = {target_page_id, *additional_target_ids}
    visited_page_ids = {curr_page_id}
    steps_taken = 0
    attempted_by_page = {}

    while curr_page_id not in targets:
        if steps_taken >= max_steps:
            print("Bounded backtracking search reached its step limit.")
            return False, curr_page_id, curr_source

        attempted = attempted_by_page.setdefault(curr_page_id, [])
        candidates = get_backtrack_candidates(
            curr_page_id,
            curr_source,
            target_page_id,
            target_page_source,
            attempted,
        )
        action = next((candidate for candidate in candidates if candidate not in attempted), None)
        if action is None:
            print(f"No untried recovery action was returned for page {curr_page_id}.")
            return False, curr_page_id, curr_source

        attempted.append(action)
        observed = execute_backtrack_action(action)
        steps_taken += 1
        if observed is None:
            return False, None, None

        next_page_id, next_source = observed
        if next_page_id in targets:
            return True, next_page_id, next_source
        if next_page_id == curr_page_id:
            curr_source = next_source
            continue
        if next_page_id in visited_page_ids:
            print("Bounded backtracking search encountered a page cycle.")
            return False, next_page_id, next_source

        visited_page_ids.add(next_page_id)
        curr_page_id, curr_source = next_page_id, next_source

    return True, curr_page_id, curr_source

def backtrack(origin_page_id, target_page_id):
    origin_source = page_sources.get(origin_page_id)
    target_source = page_sources.get(target_page_id)
    if not origin_source or not target_source:
        print("Backtracking requires cached source for both origin and target pages.")
        return 1

    candidates = get_backtrack_candidates(
        origin_page_id,
        origin_source,
        target_page_id,
        target_source,
    )
    if not candidates:
        print(f"No backtracking candidates were returned for page {origin_page_id}.")
        return 1

    pages_hit = {}
    max_convergences = 0
    action_to_max_converged_page = None
    tried_actions = set()

    for action in candidates:
        if action in tried_actions:
            continue
        tried_actions.add(action)

        observed = execute_backtrack_action(action)
        if observed is None:
            return 1
        curr_page_id, curr_source = observed

        if curr_page_id == target_page_id:
            return 0
        if curr_page_id == origin_page_id:
            continue

        page_data = pages_hit.setdefault(curr_page_id, {"times_hit": 0})
        page_data["times_hit"] += 1
        if page_data["times_hit"] > max_convergences:
            max_convergences = page_data["times_hit"]
            action_to_max_converged_page = action

        returned, return_page_id, return_source = bounded_search(
            curr_page_id,
            curr_source,
            origin_page_id,
            origin_source,
            additional_target_ids={target_page_id},
        )
        if returned and return_page_id == target_page_id:
            return 0
        if not returned:
            if return_page_id is None or return_source is None:
                return 1
            found, _, _ = bounded_search(
                return_page_id,
                return_source,
                target_page_id,
                target_source,
            )
            return 0 if found else 1

    if max_convergences >= 2 and action_to_max_converged_page is not None:
        observed = execute_backtrack_action(action_to_max_converged_page)
        if observed is None:
            return 1
        curr_page_id, curr_source = observed
        if curr_page_id == target_page_id:
            return 0
        found, _, _ = bounded_search(
            curr_page_id,
            curr_source,
            target_page_id,
            target_source,
        )
        return 0 if found else 1

    return 1

# AGENT ORCHESTRATOR: REACT (Reason + Act) LOOP
MAX_STEPS=20
MAX_SUCCESSFUL_CLICKS = 6
successful_click_count = 0
step_count=0
stop_react_loop = False
current_page_id = None

# ReAct loop initialization
# Run inspect_source tool
result = json.loads(execute_tool("inspect_source", {"full_source": True}))
# process result of tool call
if result.get("status") != "success":
    print("Initial inspect_source tool failed. Exiting.")
    print("Make sure the app is open and an appium session is setup")
    sys.exit(1)
curr_page_id = result.get("page_id")
if curr_page_id and result.get("xml_source"):
    page_sources[curr_page_id] = result["xml_source"]
# Get inventory
pending_actions = get_inventory(
    curr_page_id,
    result.get("xml_source", ""),
    in_main_loop=False
)
# Create a stack frame and transition data
frame = StackFrame(
    curr_page_id,
    None,None,
    pending_actions,
)
exploring[curr_page_id] = frame
stack_frames += [frame]
prev_page_id = curr_page_id
entered_by = pending_actions.pop()
# Execute action
result = json.loads(
    execute_tool("click_element", {
        "element_type": entered_by.element_type,
        "label_or_name": 
            entered_by.label or entered_by.identifier
    })
)
# process result of tool call
if result.get("status") != "success":
    print(result.get("error_message"))
    print("Initial transition from root page failed.")
    sys.exit(1)
# ReAct loop
while step_count < MAX_STEPS:
    # run inspect_source, and check success
    def message_1():
        print(f"inspect_source tool failed after {prev_page_id} at\
        {step_count} steps. Waiting to try again...")
        print("Waiting to try again...")
        sleep(4)
    def message_2():
        print("Requires manual intervention")
    # runs at least once
    for func in [message_1, message_2]:
        result = json.loads(
                execute_tool("inspect_source", {"full_source": True}))
        successful = result.get("status") == "success"
        if successful:
            break
        func()

    # Confirm page identity
    curr_page_id = result.get("page_id")
    if curr_page_id and result.get("xml_source"):
        page_sources[curr_page_id] = result["xml_source"]
    same_page = curr_page_id == prev_page_id
    # variable assignment takes 1 of 3 paths
    pending_actions = None
    stack_frame = StackFrame(*[None]*4)
    if same_page:
        # or stack_frames[-1]?
        pending_actions = exploring[ prev_page_id ].pending_actions

    # Classify page
    already_visited = (
        curr_page_id in exploring or
        curr_page_id in fully_explored
    )

    # Create a stack frame & inventory
    if not already_visited:
        # get inventory for the new page
        pending_actions = get_inventory(
            curr_page_id, result.get("xml_source", ""))
        # create new stack frame
        stack_frame = StackFrame(
            curr_page_id,
            prev_page_id,
            entered_by,
            pending_actions
        )
        # update meta data
        exploring[curr_page_id] = stack_frame
        stack_frames += [stack_frame]

    backtrack_reasons = [
        (already_visited and not same_page),
        not pending_actions
    ]
    if any(backtrack_reasons):
        parent_page_id = stack_frame.parent_page_id or prev_page_id
        result = backtrack(
            curr_page_id,
            parent_page_id
        )

        if result != 0:
            print("Backtracking failed; stopping traversal for manual recovery.")
            break

        # success
        if stack_frame.page_id == curr_page_id and not stack_frame.pending_actions:
            exploring.pop(curr_page_id, None)
            fully_explored[ curr_page_id ] = stack_frame
            if stack_frames and stack_frames[-1] is stack_frame:
                stack_frames.pop()

        curr_page_id = parent_page_id
        prev_page_id = parent_page_id
        # don't change state for previously visited pages
        # signal to LLM that backtrack succesful
        # TO BE IMPLEMENTED...
        continue

    # Execute next pending action
    prev_page_id = curr_page_id
    entered_by = pending_actions.pop()
    result = json.loads(execute_tool("click_element", {
        "element_type": entered_by.element_type,
        "label_or_name": 
            entered_by.label or entered_by.identifier
    }))

    step_count += 1
    print()
