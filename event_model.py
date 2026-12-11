from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class VisualEvent:
    kind: str  # "key" | "mouse_click" | "mouse_scroll" | "mouse_drag"
    label_full: str
    label_contracted: str
    icon: str
    modifiers: List[str] = field(default_factory=list)
    is_modifier_only: bool = False
    repeat_count: int = 1
    pos: Optional[Tuple[int, int]] = None
    button: Optional[str] = None      # "left" | "right" | "middle"
    scroll_dir: Optional[str] = None  # "up" | "down"

    def signature(self) -> Tuple:
        return (
            self.kind,
            tuple(self.modifiers),
            self.label_contracted,
            self.button,
            self.scroll_dir,
        )


class EventAggregator:
    """Agrupa pulsaciones idénticas consecutivas para incrementar el contador."""

    def __init__(self):
        self.last_signature: Optional[Tuple] = None
        self.current_count: int = 0

    def process(self, event: VisualEvent) -> VisualEvent:
        sig = event.signature()
        if sig == self.last_signature:
            self.current_count += 1
        else:
            self.last_signature = sig
            self.current_count = 1

        event.repeat_count = self.current_count
        return event

    def reset_streak(self) -> None:
        self.last_signature = None
        self.current_count = 0