"""The shared measurement harness: case files and checks, record and replay, the lab model with
its call ceiling, a local tracer, and a runner that writes the results file slides and lesson
pages read."""

from ink_2026_winter_ai_course.workshops_v2.shared.harness.cases import (
    Case,
    Outcome,
    grade,
    load_cases,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness.lab_model import CeilingReached, LabModel
from ink_2026_winter_ai_course.workshops_v2.shared.harness.recorder import (
    LATENCY_KEY,
    TTFT_KEY,
    NoRecording,
    Recording,
    RecordingModel,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness.runner import (
    CEILING,
    RunResult,
    run_case,
    run_set,
    summarize,
)
from ink_2026_winter_ai_course.workshops_v2.shared.harness.trace import Tracer, usage_of

__all__ = [
    "CEILING",
    "LATENCY_KEY",
    "TTFT_KEY",
    "Case",
    "CeilingReached",
    "LabModel",
    "NoRecording",
    "Outcome",
    "Recording",
    "RecordingModel",
    "RunResult",
    "Tracer",
    "grade",
    "load_cases",
    "run_case",
    "run_set",
    "summarize",
    "usage_of",
]
