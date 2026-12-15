"""Record every answer Claude gives in an eval run, and replay it later for free.

An answer is stored under a hash of the exact request: model, effort, prompts, case data, schema. So a replay
runs the real agent code, and:
- if the code changed but the requests didn't, it scores the new code at no cost
- if a prompt, a policy, a case, a schema or a decided outcome changed (the judge is told the outcome), the
  request isn't in the recording (NotRecorded). Then only a run that asks Claude the changed requests can say
  how well the agent does
"""

import hashlib
import json
import threading
from pathlib import Path

from src.agent import usage
from src.agent.llm import EFFORT, BadAnswer, Declined, Repair, StepFailed, StructuredLLM

RECORDINGS = Path(__file__).parent / "recordings"


class NotRecorded(Exception):
    """Replaying only, and this request has no recorded answer."""


def request_key(model: str, system: str, user: str, schema: type, repair: Repair | None) -> str:
    request = [model, EFFORT, system, user, schema.model_json_schema()]
    if repair:
        request += [repair.answer, repair.message]
    return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()


class Recording:
    """The answers in one file. The same request can have several answers, used in the order they were given."""

    def __init__(self, path: Path, fresh: bool = False):
        self.path = path
        self.entries: dict[str, list[dict]] = json.loads(path.read_text()) if path.exists() else {}
        self.fresh = fresh  # ignore the old answers
        self.used: dict[str, list[dict]] = {}
        self.new = 0
        self.cut_short: set[str] = set()  # cases stopped by an outage, which says nothing about the agent
        self._lock = threading.Lock()

    def next(self, key: str) -> dict | None:
        with self._lock:
            position = len(self.used.get(key, []))
            answers = [] if self.fresh else self.entries.get(key, [])
            if position >= len(answers):
                return None
            self.used.setdefault(key, []).append(answers[position])
            return answers[position]

    def add(self, key: str, entry: dict) -> None:
        with self._lock:
            self.used.setdefault(key, []).append(entry)
            self.new += 1

    def save(self, finished: set[str]) -> None:
        """Write the file. For finished cases, answers that this run didn't need are dropped."""
        kept = {k: v for k, v in self.entries.items() if v[0]["case_id"] not in finished}
        entries = {**kept, **self.used}
        ordered = dict(sorted(entries.items(), key=lambda item: (item[1][0]["case_id"], item[0])))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(ordered, indent=1, ensure_ascii=False) + "\n")


class RecordedLLM:
    """Answers from the recording; asks the real LLM, if there is one, only for what is missing."""

    def __init__(self, recording: Recording, model: str, llm: StructuredLLM | None = None):
        self.recording = recording
        self.model = model
        self.llm = llm

    def complete(self, system, user, schema, repair=None):
        key = request_key(self.model, system, user, schema, repair)
        entry = self.recording.next(key)
        if entry is None:
            entry = self._ask(key, system, user, schema, repair)
        else:
            for call in entry["calls"]:
                usage.note(usage.Call(**call))
        if "declined" in entry:
            raise Declined(entry["declined"])
        if "problem" in entry:
            raise BadAnswer(entry["problem"], entry["raw"])
        return schema.model_validate_json(json.dumps(entry["answer"]))

    def _ask(self, key, system, user, schema, repair) -> dict:
        data = json.loads(user)
        case_id = data.get("case_id") or data["case"]["case_id"]
        if self.llm is None:
            raise NotRecorded(f"{case_id}: no recorded answer for this {schema.__name__} request")
        with usage.collect() as calls:
            try:
                answer = {"answer": self.llm.complete(system, user, schema, repair).model_dump(mode="json")}
            except BadAnswer as e:
                answer = {"problem": str(e), "raw": e.answer}
            except Declined as e:
                answer = {"declined": str(e)}
            except StepFailed:
                self.recording.cut_short.add(case_id)
                raise
        entry = {"case_id": case_id, "asked_for": schema.__name__, **answer, "calls": [c.model_dump() for c in calls]}
        self.recording.add(key, entry)
        return entry
