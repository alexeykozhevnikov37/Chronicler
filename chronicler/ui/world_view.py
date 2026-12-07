"""The World screen (v10 §17.3). A stub until Task 14."""
from PySide6.QtWidgets import QWidget


class WorldView(QWidget):
    def __init__(self, window, session):
        super().__init__()
        self.main_window = window
        self.session = session
