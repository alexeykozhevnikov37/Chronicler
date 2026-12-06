import copy
from types import SimpleNamespace


def text(s):
    return SimpleNamespace(type="text", text=s)


def tool(name, input, id):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


def response(*blocks, stop="end_turn", usage=None):
    if usage is None:
        usage = SimpleNamespace(input_tokens=0, output_tokens=0,
                                cache_read_input_tokens=0, cache_creation_input_tokens=0)
    return SimpleNamespace(content=list(blocks), stop_reason=stop, usage=usage)


class FakeClient:
    """`responder` is a list of responses served in order, or a callable kwargs -> response."""

    def __init__(self, responder):
        self.responder = responder
        self.calls = []
        self._next = 0
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        if callable(self.responder):
            return self.responder(kwargs)
        r = self.responder[self._next]
        self._next += 1
        return r
