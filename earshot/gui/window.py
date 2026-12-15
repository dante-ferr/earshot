"""The main window: the transcript on the left, the answers on the right."""

import threading
import time
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
    QHBoxLayout, QLabel, QLineEdit, QListView, QMainWindow, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QSplitter, QVBoxLayout, QWidget,
)

from earshot.assistant import AGENTS
from earshot.gui import process
from earshot.gui.login import login_url
from earshot.gui.theme import scaled

MAX_LINES = 1000
LANGUAGES = ["pt", "en", "es", "fr", "de", "it"]
WHISPER_MODELS = ["large-v3", "large-v3-turbo", "medium", "small"]
# Agent model lists (subprocess) are cached so reopening settings stays instant.
_models_cache = {}


def label(text="", name=None, font=None, wrap=False):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    if font is not None:
        widget.setFont(font)
    widget.setWordWrap(wrap)
    return widget


def repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)


class Dot(QWidget):
    """The coloured dot of the status."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(10, 10)
        self.color = "#888"

    def set_color(self, color):
        self.color = color
        self.update()

    def paintEvent(self, _):
        from PySide6.QtGui import QColor, QPainter

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self.color))
        painter.drawEllipse(1, 1, 8, 8)


class Line(QFrame):
    """A heard line. Clicking it has the agent respond to it."""

    clicked = Signal(int)

    def __init__(self, number, text, font, agent_name):
        super().__init__()
        self.number = number
        self.setObjectName("line")
        self.setProperty("clickable", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"Click to have {agent_name} respond to this")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 7, 10, 7)
        layout.setSpacing(12)
        numeral = label(str(number), "lineNumber", scaled(font, 0.85))
        numeral.setMinimumWidth(numeral.fontMetrics().horizontalAdvance("0000"))
        numeral.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop)
        self.text = label(text, wrap=True)
        self.text.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.hint = label(f"Ask {agent_name} →", "lineHint", scaled(font, 0.85))
        self.hint.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.hint.setVisible(False)
        layout.addWidget(numeral, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.text, 1)
        layout.addWidget(self.hint, 0, Qt.AlignmentFlag.AlignTop)

    def set_clickable(self, clickable):
        self.setProperty("clickable", clickable)
        self.setCursor(Qt.CursorShape.PointingHandCursor if clickable else Qt.CursorShape.ArrowCursor)
        self.hint.setVisible(False)
        repolish(self)

    def mark_asked(self):
        self.setProperty("asked", True)
        repolish(self)

    def enterEvent(self, event):
        self.hint.setVisible(bool(self.property("clickable")))
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hint.setVisible(False)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        inside = self.rect().contains(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and inside and self.property("clickable"):
            self.clicked.emit(self.number)
        super().mouseReleaseEvent(event)


class LiveSpeech(QFrame):
    """The speech in progress. Clicking it sends that speech now."""

    clicked = Signal()

    def __init__(self, font):
        super().__init__()
        self.setObjectName("live")
        self.setProperty("clickable", False)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 10)
        layout.setSpacing(2)
        self.tag = label("Hearing", "liveTag", scaled(font, 0.78, QFont.Weight.DemiBold))
        self.text = label("…", wrap=True)
        self.text.setObjectName("liveText")
        layout.addWidget(self.tag)
        layout.addWidget(self.text)

    def show_speech(self, text, speaking, clickable, asking=False):
        if asking:
            caption = "Asking…"
        elif speaking and clickable:
            caption = "Hearing · click to ask now"
        elif speaking:
            caption = "Hearing"
        elif clickable:
            caption = "Waiting · click to ask now"
        else:
            caption = "Waiting"
        self.tag.setText(caption)
        self.text.setText(text or "…")
        self.setProperty("clickable", clickable and not asking)
        self.setProperty("speaking", speaking)
        hand = clickable and not asking
        self.setCursor(Qt.CursorShape.PointingHandCursor if hand else Qt.CursorShape.ArrowCursor)
        self.setToolTip("Click to ask now" if hand else "")
        repolish(self)
        self.show()

    def mouseReleaseEvent(self, event):
        inside = self.rect().contains(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and inside and self.property("clickable"):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class Card(QFrame):
    """One answer: what was heard or clicked, then the reply."""

    def __init__(self, font, tag, quote):
        super().__init__()
        self.setObjectName("card")
        self.reply = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(10)

        header = QHBoxLayout()
        header.setSpacing(8)
        chip = label(tag, "tag", scaled(font, 0.82, QFont.Weight.DemiBold))
        chip.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        header.addWidget(chip)
        header.addWidget(label(time.strftime("%H:%M"), "cardTime", scaled(font, 0.82)))
        header.addStretch(1)
        self.copy = QPushButton("Copy")
        self.copy.setObjectName("flat")
        self.copy.setFont(scaled(font, 0.85))
        self.copy.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy.clicked.connect(self._copy)
        self.copy.setVisible(False)
        header.addWidget(self.copy)
        layout.addLayout(header)

        self.quote = label(quote, "quote", wrap=True)
        self.quote.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.quote)

        self.body = label("Thinking", "thinking", wrap=True)
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.body.setOpenExternalLinks(True)
        layout.addWidget(self.body)
        self._dots = 0
        self._timer = QTimer(self, interval=400, timeout=self._tick)
        self._timer.start()

    def _tick(self):
        self._dots = (self._dots + 1) % 4
        self.body.setText("Thinking" + "." * self._dots)

    def set_quote(self, text):
        self.quote.setText(text)

    def show_reply(self, reply):
        self._timer.stop()
        self.reply = reply
        self.body.setObjectName("")
        self.body.setTextFormat(Qt.TextFormat.MarkdownText)
        self.body.setText(reply)
        self.copy.setVisible(True)
        repolish(self.body)

    def show_failure(self, message):
        self._timer.stop()
        self.setProperty("failed", True)
        self.body.setObjectName("errorText")
        self.body.setTextFormat(Qt.TextFormat.PlainText)
        self.body.setText(message)
        repolish(self)
        repolish(self.body)

    def _copy(self):
        QGuiApplication.clipboard().setText(self.reply)
        self.copy.setText("Copied")
        QTimer.singleShot(1500, lambda: self.copy.setText("Copy"))


class Panel(QFrame):
    """A rounded panel with a title and a scrolling column."""

    def __init__(self, font, title, hint, empty):
        super().__init__()
        self.setObjectName("panel")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 14, 6, 6)
        outer.setSpacing(8)
        top = QHBoxLayout()
        top.setContentsMargins(12, 0, 12, 0)
        top.addWidget(label(title.upper(), "panelTitle", scaled(font, 0.78, QFont.Weight.DemiBold)))
        top.addStretch(1)
        self.hint = label(hint, "panelHint", scaled(font, 0.82))
        top.addWidget(self.hint)
        outer.addLayout(top)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        self.column = QVBoxLayout(content)
        self.column.setContentsMargins(6, 0, 6, 6)
        self.column.setSpacing(4)
        self.empty = label(empty, "empty", wrap=True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setContentsMargins(24, 48, 24, 48)
        self.column.addWidget(self.empty)
        self.column.addStretch(1)
        self.scroll.setWidget(content)
        outer.addWidget(self.scroll, 1)

    def items(self):
        widgets = (self.column.itemAt(i).widget() for i in range(self.column.count()))
        return [w for w in widgets if w is not None and w is not self.empty]

    def add(self, widget, at_top=False):
        self.empty.setVisible(False)
        self.column.insertWidget(1 if at_top else self.column.count() - 1, widget)

    def remove(self, widget):
        self.column.removeWidget(widget)
        widget.deleteLater()
        self.empty.setVisible(not self.items())

    def clear(self):
        for widget in self.items():
            self.remove(widget)


class Transcript(Panel):
    """Heard lines, following the newest unless the user scrolled up."""

    clicked = Signal(int)
    ask = Signal()

    def __init__(self, font, agent_name):
        super().__init__(font, "Transcript", "", "")
        self.font_, self.agent_name = font, agent_name
        self.lines = {}
        self.column.setSpacing(1)
        self.live = LiveSpeech(font)
        self.live.clicked.connect(self.ask)
        self.live.hide()
        self.layout().addWidget(self.live)
        bar = self.scroll.verticalScrollBar()
        self._follow = True
        bar.valueChanged.connect(lambda value: setattr(self, "_follow", value >= bar.maximum() - 8))
        bar.rangeChanged.connect(lambda _, top: self._follow and bar.setValue(top))

    def add_line(self, number, text):
        line = Line(number, text, self.font_, self.agent_name)
        line.clicked.connect(self.clicked)
        self.lines[number] = line
        self.add(line)
        if len(self.lines) > MAX_LINES:
            oldest = min(self.lines)
            self.remove(self.lines.pop(oldest))

    def set_clickable(self, clickable):
        for line in self.lines.values():
            line.set_clickable(clickable)

    def show_live(self, text, speaking, clickable, asking=False):
        if len(text) > 400:
            text = "…" + text[-399:]
        self.live.show_speech(text, speaking, clickable, asking)
        self.empty.setVisible(False)

    def hide_live(self):
        self.live.hide()
        self.empty.setVisible(not self.items())

    def clear(self):
        super().clear()
        self.lines.clear()
        self.hide_live()


class SettingsDialog(QDialog):
    """Repository, trigger and model are saved by the CLI; the rest by the GUI."""

    # Queued from a worker thread when the agent's model list is ready.
    _models_ready = Signal(int, str, object)

    def __init__(self, parent, saved, prefs):
        super().__init__(parent)
        self.setWindowTitle("Earshot settings")
        self.setMinimumWidth(520)
        self.prefs = prefs
        self.saved = saved
        self._models_request = 0
        self._models_ready.connect(self._apply_models)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(16)
        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.repo = QLineEdit(saved.get("repo") or "")
        self.repo.setPlaceholderText("Folder of the repository")
        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.repo, 1)
        row.addWidget(browse)
        form.addRow("Repository", row)

        self.trigger = QLineEdit(saved.get("trigger") or "")
        self.trigger.setPlaceholderText("Your name, or any word or phrase")
        form.addRow("Trigger", self.trigger)

        self.agent = QComboBox()
        for key, agent in AGENTS.items():
            self.agent.addItem(agent.name, key)
        self.agent.setCurrentIndex(max(0, self.agent.findData(prefs.value("agent", "claude"))))
        form.addRow("Agent", self.agent)

        self.model = QComboBox()
        # A styled combo otherwise sizes its popup from the closed field and shows one row.
        self.model.setView(QListView())
        self.model.setMaxVisibleItems(14)
        self._draft = dict(saved.get("models") or {})
        if not self._draft.get("claude") and saved.get("model"):
            self._draft["claude"] = saved["model"]
        self._agent_key = self.agent.currentData()
        self._model_choice = self._draft.get(self._agent_key) or ""
        self.agent.currentIndexChanged.connect(self._list_models)
        self._list_models()
        form.addRow("Model", self.model)

        self.language = self._combo(LANGUAGES, prefs.value("language", "pt"))
        form.addRow("Spoken language", self.language)
        self.whisper = self._combo(WHISPER_MODELS, prefs.value("whisper", "large-v3"))
        form.addRow("Speech model", self.whisper)

        self.transcribe_only = QCheckBox("Only transcribe, never call the agent")
        self.transcribe_only.setChecked(prefs.value("transcribe_only", False, type=bool))
        form.addRow("", self.transcribe_only)
        layout.addLayout(form)

        hint = label("Repository and trigger are shared with the command line. "
                     "Each agent keeps its own model.", "formHint", wrap=True)
        layout.addWidget(hint)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                        | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setObjectName("primary")
        self.buttons.accepted.connect(self._save)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    @staticmethod
    def _combo(values, current):
        combo = QComboBox()
        combo.addItems(values)
        index = combo.findText(current)
        if index < 0 and current:
            combo.addItem(current)
            index = combo.count() - 1
        combo.setCurrentIndex(max(0, index))
        return combo

    def _list_models(self):
        """Fill the model options without blocking the dialog open."""
        key = self.agent.currentData()
        if self._agent_key != key:
            chosen = self.model.currentText().strip()
            if chosen:
                self._draft[self._agent_key] = chosen
            self._agent_key = key
            self._model_choice = self._draft.get(key) or ""
            self.model.clear()
        agent = AGENTS[key]
        text = self.model.currentText() or self._model_choice
        self._models_request += 1
        request = self._models_request
        if key in _models_cache:
            self._apply_models(request, text, _models_cache[key])
            return
        # The saved model alone is not the menu. Show the known list, then the CLI's.
        self._apply_models(request, text, agent().offered())

        def fetch():
            try:
                models = agent().models()
            except Exception:  # a listing that fails keeps the models already shown
                models = agent().offered()
            if not models:
                models = agent().offered()
            _models_cache[key] = models
            self._models_ready.emit(request, text, models)

        threading.Thread(target=fetch, daemon=True).start()

    def _apply_models(self, request, text, models):
        if request != self._models_request:
            return
        agent = AGENTS[self.agent.currentData()]
        if not models:
            models = agent().offered()
        # A choice made while the CLI list was still loading beats the text from when it started.
        current = self.model.currentText().strip()
        if current:
            text = current
        reopen = self.model.view().isVisible()
        self.model.clear()
        names = {name for name, _ in models}
        for name, description in models:
            self.model.addItem(name)
            if description:
                self.model.setItemData(self.model.count() - 1, description, Qt.ItemDataRole.ToolTipRole)
        if text and text not in names:
            self.model.insertItem(0, text)
        pick = text if text and self.model.findText(text) >= 0 else agent.default_model
        index = self.model.findText(pick)
        self.model.setCurrentIndex(index if index >= 0 else 0)
        self._model_choice = self.model.currentText()
        if reopen:
            self.model.hidePopup()
            self.model.showPopup()

    def done(self, result):
        self._models_request += 1  # ignore listings that finish after the dialog closes
        try:
            self._models_ready.disconnect(self._apply_models)
        except (RuntimeError, TypeError):
            pass
        super().done(result)

    def _browse(self):
        start = self.repo.text() or str(Path.home())
        if path := QFileDialog.getExistingDirectory(self, "Repository", start):
            self.repo.setText(path)

    def _save(self):
        changes = {"repo": self.repo.text().strip(), "trigger": self.trigger.text().strip()}
        for key, value in changes.items():
            if not value:
                QMessageBox.warning(self, "Earshot", f"The {key} is needed.")
                return
            if value != self.saved.get(key):
                if error := process.save_setting(key, value):
                    QMessageBox.warning(self, "Earshot", error)
                    return
        self._draft[self.agent.currentData()] = self.model.currentText().strip()
        original = dict(self.saved.get("models") or {})
        if not original.get("claude") and self.saved.get("model"):
            original["claude"] = self.saved["model"]
        for agent, value in self._draft.items():
            if value and value != (original.get(agent) or ""):
                if error := process.save_setting("model", value, agent):
                    QMessageBox.warning(self, "Earshot", error)
                    return
        self.prefs.setValue("agent", self.agent.currentData())
        self.prefs.setValue("language", self.language.currentText().strip() or "pt")
        self.prefs.setValue("whisper", self.whisper.currentText().strip() or "large-v3")
        self.prefs.setValue("transcribe_only", self.transcribe_only.isChecked())
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self, font, colors):
        super().__init__()
        self.font_, self.colors = font, colors
        self.prefs = QSettings("earshot", "gui")
        self.listener = process.Listener(self)
        self.listener.event.connect(self._on_event)
        self.listener.stopped.connect(self._on_stopped)
        self.cards = {}  # request number -> Card
        self.saved = {}
        self.can_respond = False
        self._asking = False
        self._login_url = None
        self._restart_pending = False

        self.setWindowTitle("Earshot")
        self.resize(1180, 760)
        self.setMinimumSize(720, 480)
        root = QWidget()
        self.setCentralWidget(root)
        page = QVBoxLayout(root)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        page.addWidget(self._header())

        body = QVBoxLayout()
        body.setContentsMargins(16, 14, 16, 16)
        body.setSpacing(12)
        self.login_banner = self._login_banner()
        body.addWidget(self.login_banner)
        self.banner = self._banner()
        body.addWidget(self.banner)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(12)
        splitter.setChildrenCollapsible(False)
        self.transcript = Transcript(font, self._agent_name())
        self.transcript.clicked.connect(self._respond)
        self.transcript.ask.connect(self._ask_now)
        self.answers = Panel(font, "Answers", "", "")
        splitter.addWidget(self.transcript)
        splitter.addWidget(self.answers)
        splitter.setSizes([620, 540])
        body.addWidget(splitter, 1)
        page.addLayout(body, 1)

        QShortcut(QKeySequence("Ctrl+Return"), self, self._toggle)
        QShortcut(QKeySequence("Ctrl+,"), self, self._open_settings)
        self._set_status("Stopped", colors.faint)
        self._refresh_settings()
        self._update_texts()

    # Layout

    def _header(self):
        header = QFrame()
        header.setObjectName("header")
        row = QHBoxLayout(header)
        row.setContentsMargins(20, 12, 16, 12)
        row.setSpacing(10)
        row.addWidget(label("Earshot", "wordmark", scaled(self.font_, 1.25, QFont.Weight.Bold)))
        row.addSpacing(10)
        self.dot = Dot()
        row.addWidget(self.dot)
        self.status = label("", "status")
        row.addWidget(self.status)
        row.addStretch(1)
        self.trigger_chip = label("", "chip", scaled(self.font_, 0.9))
        self.repo_chip = label("", "chip", scaled(self.font_, 0.9))
        row.addWidget(self.trigger_chip)
        row.addWidget(self.repo_chip)
        row.addSpacing(6)
        settings = QPushButton("Settings")
        settings.setToolTip("Ctrl+,")
        settings.clicked.connect(self._open_settings)
        row.addWidget(settings)
        self.start = QPushButton("Start listening")
        self.start.setObjectName("primary")
        self.start.setToolTip("Ctrl+Enter")
        self.start.setMinimumWidth(self.start.fontMetrics().horizontalAdvance("Start listening") + 40)
        self.start.clicked.connect(self._toggle)
        row.addWidget(self.start)
        return header

    def _login_banner(self):
        banner = QFrame()
        banner.setObjectName("loginBanner")
        row = QHBoxLayout(banner)
        row.setContentsMargins(14, 10, 10, 10)
        row.setSpacing(12)
        self.login_text = label("", "bannerText", wrap=True)
        row.addWidget(self.login_text, 1)
        self.login_button = QPushButton("Open login page")
        self.login_button.setObjectName("primary")
        self.login_button.clicked.connect(self._open_login)
        self.login_button.hide()
        row.addWidget(self.login_button, 0, Qt.AlignmentFlag.AlignVCenter)
        banner.hide()
        return banner

    def _banner(self):
        banner = QFrame()
        banner.setObjectName("banner")
        row = QHBoxLayout(banner)
        row.setContentsMargins(14, 8, 8, 8)
        self.banner_text = label("", "bannerText", wrap=True)
        self.banner_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        row.addWidget(self.banner_text, 1)
        close = QPushButton("Dismiss")
        close.setObjectName("flat")
        close.clicked.connect(banner.hide)
        row.addWidget(close)
        banner.hide()
        return banner

    def _agent_name(self):
        agent = AGENTS.get(self.prefs.value("agent", "claude")) or next(iter(AGENTS.values()))
        return agent.name

    def _update_texts(self):
        agent = self._agent_name()
        trigger = self.saved.get("trigger") or "the trigger"
        if self.prefs.value("transcribe_only", False, type=bool):
            what = "Only transcribing: the agent is off."
        else:
            what = (f"Say “{trigger}” followed by a question. Click the live line to ask now, "
                    f"or any line to have {agent} respond to it.")
        self.transcript.empty.setText(f"Nothing heard yet.\n{what}")
        self.transcript.hint.setText("Click the live line to ask now" if self.can_respond else "")
        self.answers.empty.setText(f"{agent}'s answers appear here.")
        self.transcript.agent_name = agent

    def _refresh_settings(self):
        try:
            self.saved = process.saved_settings()
        except RuntimeError as error:
            self._show_error(str(error))
            self.saved = {}
        trigger, repo = self.saved.get("trigger"), self.saved.get("repo")
        self.trigger_chip.setText(f"Trigger  “{trigger}”" if trigger else "No trigger")
        self.repo_chip.setText(Path(repo).name if repo else "No repository")
        self.repo_chip.setToolTip(repo or "")

    def _set_status(self, text, color):
        self.status.setText(text)
        self.dot.set_color(color)

    def _show_error(self, message):
        self.banner_text.setText(message)
        self.banner.show()

    def _show_login(self, message):
        """One prompt and a button, instead of the login command's own log."""
        url = login_url(message)
        if url and url != self._login_url:
            self._login_url = url
            self.login_button.show()
            QDesktopServices.openUrl(QUrl(url))
        agent = self._agent_name()
        if self._login_url:
            self.login_text.setText(
                f"Sign in through your browser to use {agent}. Earshot continues when that finishes.")
        else:
            self.login_text.setText(f"Starting the {agent} login…")
        self._set_status("Waiting for login…", self.colors.busy)
        self.login_banner.show()

    def _open_login(self):
        if self._login_url:
            QDesktopServices.openUrl(QUrl(self._login_url))

    def _hide_login(self):
        self._login_url = None
        self.login_button.hide()
        self.login_banner.hide()

    # Actions

    def _session_settings(self):
        """Settings the running listener was started with."""
        agent = self.prefs.value("agent", "claude")
        models = self.saved.get("models") or {}
        model = models.get(agent) or ""
        if agent == "claude" and not model:
            model = self.saved.get("model") or ""
        return {
            "repo": self.saved.get("repo"),
            "trigger": self.saved.get("trigger"),
            "agent": agent,
            "model": model,
            "language": self.prefs.value("language", "pt"),
            "whisper": self.prefs.value("whisper", "large-v3"),
            "transcribe_only": bool(self.prefs.value("transcribe_only", False, type=bool)),
        }

    def _open_settings(self):
        before = self._session_settings()
        dialog = SettingsDialog(self, self.saved, self.prefs)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._refresh_settings()
            self._update_texts()
            if self.listener.running:
                after = self._session_settings()
                model_changed = (before["agent"], before["model"], before["whisper"]) != (
                    after["agent"], after["model"], after["whisper"])
                if model_changed:
                    self._restart_listening()
                elif before != after:
                    self._show_error("Restart listening for the new settings to apply.")
            return True
        return False

    def _restart_listening(self):
        """Stop the current listener and start again once it has exited."""
        self._restart_pending = True
        self.banner.hide()
        self.listener.stop()
        self.start.setEnabled(False)
        self._set_status("Restarting…", self.colors.busy)

    def _toggle(self):
        if self.listener.running:
            self._restart_pending = False
            self.listener.stop()
            self.start.setEnabled(False)
            self._set_status("Stopping…", self.colors.busy)
        else:
            self._start()

    def _start(self):
        if not (self.saved.get("repo") and self.saved.get("trigger")):
            if not self._open_settings() or not (self.saved.get("repo") and self.saved.get("trigger")):
                self.start.setEnabled(True)
                return
        self.start.setEnabled(True)
        args = ["--agent", self.prefs.value("agent", "claude"),
                "--language", self.prefs.value("language", "pt"),
                "--whisper", self.prefs.value("whisper", "large-v3")]
        if self.prefs.value("transcribe_only", False, type=bool):
            args.append("--no-answer")
        self.banner.hide()
        self._hide_login()
        self.transcript.clear()  # line numbers start again with each run
        self.listener.start(args)
        self._set_status("Starting…", self.colors.busy)
        self.start.setText("Stop")
        self.start.setProperty("running", True)
        repolish(self.start)

    def _respond(self, number):
        if not (self.listener.running and self.can_respond):
            return
        self.transcript.lines[number].mark_asked()
        self.listener.respond(number)

    def _ask_now(self):
        if not (self.listener.running and self.can_respond) or self._asking:
            return
        self._asking = True
        self._set_status("Asking…", self.colors.busy)
        self.transcript.live.show_speech(self.transcript.live.text.text(), speaking=True,
                                         clickable=False, asking=True)
        self.listener.ask()

    def _show_hearing(self, text, speaking):
        if not text and not speaking:
            self._asking = False
            self.transcript.hide_live()
            if self.listener.running:
                self._set_status("Listening", self.colors.ok)
            return
        if speaking and text and not text.endswith("…"):
            text += " …"
        if self._asking:
            self.transcript.show_live(text, speaking, clickable=False, asking=True)
            self._set_status("Asking…", self.colors.busy)
            return
        self.transcript.show_live(text, speaking, self.can_respond)
        self._set_status("Hearing…" if speaking else "Waiting…", self.colors.busy)

    # Events from the CLI

    def _on_event(self, event):
        kind = event["event"]
        if kind == "login":
            self._show_login(event["message"])
        elif kind == "loading":
            self._set_status(f"Loading the {event['whisper']} speech model…", self.colors.busy)
        elif kind == "listening":
            self.banner.hide()
            self._hide_login()
            self.can_respond = event.get("can_respond", False)
            self._set_status("Listening", self.colors.ok)
            self.trigger_chip.setText(f"Trigger  “{event['trigger']}”")
            self._update_texts()
        elif kind == "hearing":
            self._show_hearing(event.get("text") or "", event.get("speaking", False))
        elif kind == "heard":
            self.transcript.add_line(event["line"], event["text"])
            self.transcript.lines[event["line"]].set_clickable(self.can_respond)
        elif kind in ("sending", "responding"):
            if kind == "responding":
                tag = f"Clicked · line {event['line']}"
            elif event.get("respond"):
                tag = "Asked now"
            else:
                tag = "Trigger"
            card = Card(self.font_, tag, event["text"])
            self.cards[event["request"]] = card
            self.answers.add(card, at_top=True)
            self.answers.scroll.verticalScrollBar().setValue(0)
        elif kind == "answer" and (card := self.cards.get(event["request"])):
            card.show_reply(event["reply"])
        elif kind == "failed" and (card := self.cards.get(event["request"])):
            card.show_failure(event["message"])
        elif kind == "no_question" and (card := self.cards.pop(event["request"], None)):
            self.answers.remove(card)
        elif kind == "error":
            self._show_error(event["message"])

    def _on_stopped(self, code, message):
        self._hide_login()
        self.can_respond = False
        self._asking = False
        self.transcript.hide_live()
        self.transcript.set_clickable(False)
        for card in self.cards.values():
            if card._timer.isActive():
                card.show_failure("Stopped before the answer came.")
        self.cards.clear()
        restart = self._restart_pending and not code
        self._restart_pending = False
        if restart:
            self._start()
            return
        self._update_texts()
        self.start.setEnabled(True)
        self.start.setText("Start listening")
        self.start.setProperty("running", False)
        repolish(self.start)
        if code:
            self._set_status("Stopped with an error", self.colors.danger)
            self._show_error(message or f"earshot stopped (exit code {code}).")
        else:
            self._set_status("Stopped", self.colors.faint)

    def closeEvent(self, event):
        self._restart_pending = False
        self.listener.stop()
        self.listener.wait(4000)
        super().closeEvent(event)
