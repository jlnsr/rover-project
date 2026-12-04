I am building a Python ReAct Orchestrator using the google-genai SDK and gemini-flash-2.5 model to systematically crawl the Rover app in a depth-first manner. This agent uses a suite of custom Bash utilities that wrap Appium CLI commands to perform automated interactions on the Rover app running on the iOS device.

Current architecture & invariants to preserve:
1. Tool Execution (`execute_tool`):
   - Runs Bash utilities via `subprocess.run([script_path, *args], check=False, capture_output=True, text=True)`.
   - Returns a `json.dumps()` string envelope (`tool_name`, `tool_input`, `status`, `output`, `error_message`), which the main loop wraps in Anthropic's `{"type": "tool_result", "tool_use_id": block.id, "content": result}` structure.
   - `inspect_source.sh` supports `--get-page-id`, `--preview [len]`, and `--full_source`. When `--get-page-id` is passed, it prints `PAGE_ID:<hash>` on line 1, which `execute_tool` parses via `raw_stdout.partition("\n")` into `result["page_id"]` and `result["xml_source"]`.
2. SDK Object Handling:
   - Iterate over `response.content` using Pydantic attributes (`block.type`, `block.name`, `block.input`, `block.id`), not dict subscripts.
3. Context Pruning (`context_prune`):
   - Triggered whenever `inspect_source_call_count >= 4 and inspect_source_call_count % 2 == 0` (after appending the new `user` tool_result message).
   - Walks backward through `messages` to find the last 4 unpruned `inspect_source` `tool_result` blocks, deletes `"xml_source"` from the 2 oldest in that window (`window[2:]`) while keeping `"page_id"`, and re-serializes `block["content"]`.

Please inspect the Python orchestrator and the Bash scripts in this workspace, check that the CLI flags, output parsing, and context pruning align with these specs, and help me wire up and test the complete ReAct loop.