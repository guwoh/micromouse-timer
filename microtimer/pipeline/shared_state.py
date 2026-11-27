from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Optional

from core.models import FramePacket


@dataclass
class SharedFrameState:
    latest: Optional[FramePacket] = None
    lock: threading.Lock = field(default_factory=threading.Lock)
    changed: threading.Condition = field(init=False)

    def __post_init__(self):
        self.changed = threading.Condition(self.lock)

    def publish(self, packet):
        with self.changed:
            self.latest = packet
            self.changed.notify_all()
