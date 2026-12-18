| Agent | LLM | iOS Rover App |
| :---- | :---- | :---- |
| sends SYS\_PROMPT, start message together with… runs `inspect_source`, (no need to confirm page identity, since this is FIRST page) | x | (starts on **Page A**) |
| x | analyzes **xml source**, decides on *eligible* **actions** to take | x |
| executes the first **pending action** (from **Page A**) | x | x |
| x | x | loads **Page B** |
| runs `inspect_source`. Confirm **Page B** is NOT **Page A**. | x | x |
| x | analyzes **xml source**, decides on *eligible* **actions** to take | x |
| executes the first **pending action** (from **Page B**) | x |  |
| x | x | loads **Page C** |