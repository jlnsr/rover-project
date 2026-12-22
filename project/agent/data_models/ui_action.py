from dataclasses import dataclass

@dataclass(frozen=True)
class UIAction:
    element_type: str
    identifier: str
    label: str = ""
