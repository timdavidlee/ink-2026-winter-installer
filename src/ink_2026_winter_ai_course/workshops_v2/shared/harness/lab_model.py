"""The model a lab's plumbing hands to your loop: the recording model with a hard ceiling on
model calls, so a loop that never stops ends at call CEILING + 1 instead of spending the key."""

from typing import Any

from langchain_core.outputs import ChatGeneration, ChatResult

from ink_2026_winter_ai_course.workshops_v2.shared.harness.recorder import (
    RecordingModel,
    request_key,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness.runner import CEILING


class CeilingReached(Exception):
    """The run asked for more than `ceiling` model calls."""


class LabModel(RecordingModel):
    """The recording model with a hard ceiling: model call number `ceiling` + 1 raises
    CeilingReached. `calls` counts the calls asked for so far, including the one that raised.

    With `reuse_recorded` set (maintainers, when recording), a request already in the recording
    replays and any other request calls the live model and is recorded. Use it to record a second
    scenario into a file whose first scenario starts with the same request.
    """

    calls: int = 0
    ceiling: int = CEILING
    reuse_recorded: bool = False

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        self.calls += 1
        if self.calls > self.ceiling:
            raise CeilingReached(f"model call {self.calls} is over the ceiling of {self.ceiling}")
        if self.reuse_recorded:
            key = request_key(messages, {**self.settings, **kwargs, "stop": stop}, self.run)
            if key in self.recording.replies:
                return ChatResult(generations=[ChatGeneration(message=self.recording.get(key))])
        return super()._generate(messages, stop, run_manager, **kwargs)
