"""A stand-in for WorldSession with canned messages; records every call."""
from chronicler.messages import Message, Part
from chronicler.session import Status, UndoNotice


class FakeSession:
    def __init__(self, name: str = "Testia"):
        self.name = name
        self.calls: list[tuple] = []
        self.closed = False
        self.span_error: str | None = None
        self.messages = [self._message(1, "genesis", name, "The world begins.")]
        self._status = Status(f"{name} Year 100", ["Karth: raids"], False, False, False)

    @staticmethod
    def _message(id: int, kind: str, text: str, reply: str) -> Message:
        return Message(id=id, kind=kind, text=text, state="done", parts=[Part("narrative", id, reply)])

    def _add(self, kind: str, text: str) -> Message:
        m = self._message(len(self.messages) + 1, kind, text, f"Reply to {text}")
        self.messages.append(m)
        return m

    def status(self) -> Status:
        return self._status

    def check_span(self, span):
        self.calls.append(("check_span", span))
        return self.span_error

    def observe(self, span):
        self.calls.append(("observe", span))
        return self._add("observe", "Observe")

    def intervene(self, text, span, ask):
        self.calls.append(("intervene", text, span))
        return self._add("intervene", text)

    def explore(self, text, ask_question):
        self.calls.append(("explore", text))
        return self._add("explore", text)

    def answer_inquiry(self, choice):
        self.calls.append(("answer_inquiry", choice))
        return self._add("observe", "answer")

    def undo(self) -> UndoNotice:
        self.calls.append(("undo",))
        return UndoNotice("Undone.")

    def stop(self) -> None:
        self.calls.append(("stop",))

    def close(self) -> None:
        self.closed = True
        self.calls.append(("close",))
