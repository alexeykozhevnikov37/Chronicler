"""The Next actions block and the choice block widget (v10 §17.3, §17.5). Minimal until Task 15."""
from PySide6.QtWidgets import QLabel, QRadioButton, QVBoxLayout, QWidget

from chronicler.calendar import Span


class ChoiceBlockWidget(QWidget):
    """A read-only view of a choice block: the brief and the options; the chosen one is checked."""

    def __init__(self, block: dict, chosen: dict | None = None, read_only: bool = True):
        super().__init__()
        self.block = block
        self.chosen = chosen
        self.brief_label = QLabel(block.get("brief", ""))
        self.brief_label.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.addWidget(self.brief_label)
        self.radios: list[QRadioButton] = []
        texts = ["Your own text"] + list(block.get("options", []))
        for number, text in enumerate(texts, 1):
            radio = QRadioButton(text)
            radio.setChecked(chosen is not None and chosen.get("option") == number)
            radio.setEnabled(False)
            self.radios.append(radio)
            layout.addWidget(radio)


class NextActions(QWidget):
    def __init__(self, world_view, session):
        super().__init__()
        self.world_view = world_view
        self.session = session

    def run_observe(self, span: Span | None) -> None:
        self.world_view.run_action("observe", lambda: self.session.observe(span), span)

    def refresh(self) -> None:
        pass
