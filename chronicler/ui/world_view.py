"""The World screen (v10 §17.3, §17.4): the Chronicle panel, the selected message and the status."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QListWidget, QPushButton, QScrollArea, QVBoxLayout, QWidget

from chronicler.calendar import Span
from chronicler.blocks import ChoiceBlock
from chronicler.session import Rejected, UndoNotice
from chronicler.ui import texts
from chronicler.ui.debug_view import DebugDialog
from chronicler.ui.actions_view import ChoiceBlockWidget, NextActions, QuestionWidget

HOURGLASS = ("⏳", "⌛")
ERROR_STYLE = "color: red;"
PARAGRAPHS = ("note", "narrative", "text")
RED = ("error", "failure")
HEADER_KINDS = ("observe", "intervene")
ONGOING_TITLE = "Ongoing events:"


def _label(text: str = "", style: str = "") -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse)
    if style:
        label.setStyleSheet(style)
    return label


class ChroniclePanel(QWidget):
    def __init__(self):
        super().__init__()
        self.header = QLabel("Chronicle")
        self.list = QListWidget()
        self.list.setTextElideMode(Qt.ElideRight)
        self.list.setWordWrap(False)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout = QVBoxLayout(self)
        layout.addWidget(self.header)
        layout.addWidget(self.list)
        self._glyph = ""

    @staticmethod
    def row_text(message) -> str:
        return " ".join(message.text.split())

    def set_hourglass(self, glyph: str, last_text: str) -> None:
        self._glyph = glyph
        item = self.list.item(self.list.count() - 1)
        if item is not None:
            item.setText(f"{glyph} {last_text}" if glyph else last_text)

    def hourglass_text(self) -> str:
        return self._glyph


class StatusArea(QWidget):
    def __init__(self):
        super().__init__()
        self.status_label = QLabel("")
        self.ongoing_title = QLabel(ONGOING_TITLE)
        self.ongoing_labels: list[QLabel] = []
        self._layout = QVBoxLayout(self)
        self._layout.addWidget(self.status_label)
        self._layout.addWidget(self.ongoing_title)

    def show_status(self, status) -> None:
        self.status_label.setText(status.line)
        for label in self.ongoing_labels:
            self._layout.removeWidget(label)
            label.deleteLater()
        self.ongoing_labels = [_label(line) for line in status.ongoing]
        for label in self.ongoing_labels:
            self._layout.addWidget(label)
        self.ongoing_title.setVisible(bool(status.ongoing))


class MessageView(QWidget):
    """The text of one message and its parts, in order."""

    def __init__(self):
        super().__init__()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self.widgets: list[QWidget] = []
        self.pending: QWidget | None = None   # an asked question or block, shown below the parts
        self.on_choice = lambda choice: None

    def show_message(self, message, is_last: bool) -> None:
        for w in self.widgets:
            self._layout.removeWidget(w)
            if w is self.pending:
                w.hide()
            else:
                w.deleteLater()
        self.widgets = []
        if message is None:
            return
        title = _label(message.text)
        title.setStyleSheet("font-weight: bold;")
        self._add(title)
        for part in message.parts:
            if part.type in PARAGRAPHS:
                self._add(_label(part.text))
            elif part.type in RED:
                self._add(_label(part.text, ERROR_STYLE))
            elif part.type == "question":
                self._add(_label(part.text))
                if part.reply is not None:
                    self._add(_label(part.reply))
            elif part.type == "block" and part.block is not None:
                widget = ChoiceBlockWidget(part.block)
                if part.chosen is not None or not is_last:
                    widget.read_only(part.chosen)
                else:
                    widget.chosen.connect(self.on_choice)
                self._add(widget)
        if is_last and self.pending is not None:
            self._add(self.pending)
            self.pending.show()   # it was hidden when the last render removed it

    def open_block(self) -> ChoiceBlockWidget | None:
        return next((w for w in self.widgets if isinstance(w, ChoiceBlockWidget) and not w.is_read_only()), None)

    def _add(self, w: QWidget) -> None:
        self.widgets.append(w)
        self._layout.addWidget(w)


class WorldView(QWidget):
    def __init__(self, window, session):
        super().__init__()
        self.main_window = window
        self.session = session
        self.runner = window.runner
        self._acting = False
        self._action_kind = ""
        self._phase = "normal"
        self._event: dict | None = None
        self._span: Span | None = None
        self._glyph_index = 0
        self._awaiting = False   # the worker waits in runner.ask for an answer

        self.panel = ChroniclePanel()
        self.message_view = MessageView()
        self.header_label = QLabel("")
        self.waiting_label = QLabel("")
        self.status = StatusArea()
        self.notice_label = _label()
        self.actions = NextActions(self, session)
        self.debug_button = QPushButton("Debug")
        self.debug_button.clicked.connect(self._debug_clicked)

        content = QWidget()
        col = QVBoxLayout(content)
        for w in (self.header_label, self.message_view, self.waiting_label, self.status,
                  self.notice_label, self.actions, self.debug_button):
            col.addWidget(w)
        col.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        row = QHBoxLayout(self)
        row.addWidget(self.panel, 1)
        row.addWidget(scroll, 3)

        self.timer = QTimer(self)
        self.timer.setInterval(window.settings.limits.hourglass_ms)
        self.timer.timeout.connect(self._tick)
        self.panel.list.currentRowChanged.connect(self._selected)
        self.runner.progress.connect(self._on_progress)
        self.runner.finished.connect(self._on_finished)
        self.runner.failed.connect(self._on_failed)
        self.runner.asked.connect(self._on_asked)
        self.message_view.on_choice = self._block_chosen
        self.refresh()

    # ---- state ---------------------------------------------------------------
    def _items(self) -> list:
        return self.session.messages.items

    def _last(self):
        items = self._items()
        return items[-1] if items else None

    def _running(self) -> bool:
        last = self._last()
        return self._acting or (last is not None and last.state == "running")

    def _selected_message(self):
        row = self.panel.list.currentRow()
        items = self._items()
        return items[row] if 0 <= row < len(items) else None

    def _is_last_selected(self) -> bool:
        return self.panel.list.currentRow() == self.panel.list.count() - 1

    # ---- refreshing ------------------------------------------------------------
    def refresh(self) -> None:
        """Reload the rows, the status and the selected message from the session."""
        items = self._items()
        lst = self.panel.list
        old_count = lst.count()
        lst.blockSignals(True)
        for i, m in enumerate(items):
            if i < lst.count():
                lst.item(i).setText(self.panel.row_text(m))
            else:
                lst.addItem(self.panel.row_text(m))
        while lst.count() > len(items):
            lst.takeItem(lst.count() - 1)
        row = lst.currentRow()
        if len(items) > old_count or row < 0 or row >= len(items):
            row = len(items) - 1      # a message just sent becomes the selected one
        lst.setCurrentRow(row)
        lst.blockSignals(False)
        self.panel.set_hourglass(self.panel.hourglass_text(), self._last_row_text())
        self.status.show_status(self.session.status())
        self.actions.refresh()
        self._render()

    def _selected(self, row: int) -> None:
        self._render()

    def _render(self) -> None:
        message = self._selected_message()
        is_last = self._is_last_selected()
        self.message_view.show_message(message, is_last)
        running = self._running()
        kind = self._action_kind if self._acting else (message.kind if message else "")
        self.header_label.setVisible(is_last and running and kind in HEADER_KINDS)
        self.waiting_label.setVisible(is_last and running)
        self.status.setVisible(is_last)
        self.actions.setVisible(is_last and not running)
        self.notice_label.setVisible(is_last and bool(self.notice_label.text()))
        self.debug_button.setVisible(message is not None and bool(message.parts))
        self._update_texts()
        self._update_timer(running)

    def _update_texts(self) -> None:
        self.header_label.setText(texts.header_text(self._span))
        self.waiting_label.setText(texts.waiting_text(self._event, self._phase))

    def _update_timer(self, running: bool) -> None:
        if running and not self.timer.isActive():
            self._glyph_index = 0
            self.timer.start()
            self._tick()
        elif not running and self.timer.isActive():
            self.timer.stop()
            self.panel.set_hourglass("", self._last_row_text())

    def _last_row_text(self) -> str:
        last = self._last()
        return self.panel.row_text(last) if last is not None else ""

    def _tick(self) -> None:
        self.panel.set_hourglass(HOURGLASS[self._glyph_index % 2], self._last_row_text())
        self._glyph_index += 1

    # ---- actions ---------------------------------------------------------------
    def run_action(self, kind: str, fn, span: Span | None = None) -> None:
        """Start an action on the worker: the notice goes, the header waits for the span."""
        self.notice_label.setText("")
        self._acting = True
        self._action_kind = kind
        self._phase = "normal"
        self._event = None
        self._span = span
        self.runner.start(fn)
        self._render()

    def show_notice(self, notice: UndoNotice) -> None:
        self.notice_label.setText(notice.text)
        self._render()

    @property
    def question_widget(self) -> QuestionWidget | None:
        w = self.message_view.pending
        return w if isinstance(w, QuestionWidget) else None

    @property
    def block_widget(self) -> ChoiceBlockWidget | None:
        w = self.message_view.pending
        return w if isinstance(w, ChoiceBlockWidget) else self.message_view.open_block()

    def _on_asked(self, obj) -> None:
        self._awaiting = True
        if isinstance(obj, ChoiceBlock):
            self.message_view.pending = None
            self._render()
            if self.message_view.open_block() is None:   # the session has not put it in the message
                widget = ChoiceBlockWidget(obj)
                widget.chosen.connect(self._block_chosen)
                self.message_view.pending = widget
                self._render()
        elif isinstance(obj, str):
            widget = QuestionWidget(obj)
            widget.answered.connect(self._question_answered)
            self.message_view.pending = widget
            self._render()

    def _question_answered(self, text: str) -> None:
        self._answer(text)

    def _answer(self, value) -> None:
        self._awaiting = False
        self.message_view.pending = None
        self.runner.answer(value)

    def _block_chosen(self, choice) -> None:
        if self._awaiting:
            self._answer(choice)
        elif not self._running():   # a paused step: the answer resumes it
            self.run_action("answer", lambda: self.session.answer_inquiry(choice))

    def _debug_clicked(self) -> None:
        message = self._selected_message()
        if message is None:
            return
        self.debug_dialog = DebugDialog(message, self)
        self.debug_dialog.show()

    # ---- worker events ---------------------------------------------------------
    def _on_progress(self, event: dict) -> None:
        kind = event.get("kind")
        if kind == "message":
            self.refresh()
            return
        if kind == "span":
            self._span = Span(event.get("years", 0), event.get("months", 0), event.get("days", 0))
        elif kind == "phase":
            self._phase = event.get("phase", "normal")
        self._event = event
        self._update_texts()

    def _on_finished(self, result) -> None:
        if not self._acting:
            return
        self._acting = False
        self._awaiting = False
        self.message_view.pending = None
        if isinstance(result, UndoNotice):
            self.notice_label.setText(result.text)
        self.refresh()
        self.actions.finished(result)
        if isinstance(result, Rejected):
            self.actions.rejected(result)

    def _on_failed(self, reason: str) -> None:
        if not self._acting:
            return
        self._acting = False
        self._awaiting = False
        self.message_view.pending = None
        self.notice_label.setText(reason)
        self.refresh()
