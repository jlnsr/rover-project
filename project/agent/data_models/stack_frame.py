from dataclasses import dataclass, field
from typing import Optional, List

from .ui_action import UIAction

@dataclass
class StackFrame:
    page_id: str
    parent_page_id: Optional[str]  # None for the root
    entered_by: Optional[UIAction]  # None for the root
    pending_actions: List[UIAction] = field(default_factory=list)
