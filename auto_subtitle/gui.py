"""Graphical interface: choose a video, check the text, pick a look, save."""
import html
import json
import os
import shutil
import sys
import tempfile
import unicodedata

import ffmpeg
from PySide6.QtCore import QLocale, QObject, QProcess, QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QFontDatabase, QFontInfo, QFontMetrics, QIcon, QPixmap)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox,
    QDoubleSpinBox, QFileDialog,
    QFontComboBox, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QScrollArea,
    QSizePolicy,
    QSlider, QStackedWidget, QStyle,
    QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

from .burn import DEFAULT_FONT, FONTS, encode, preview, save_ass, video_size
from .enhance import audio_filter_text
from .join import join_command
from .translations import (
    INTERFACE_LANGUAGES, interface_language, language_name, set_interface_language, tr)
from .utils import LANGUAGES, POSITIONS, filename, hex2ass, retype_cue, split_segments

VIDEO_FILES = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".mpg", ".mpeg", ".3gp", ".ts", ".wmv")
ACCURACY = [("Best (recommended)", "turbo"), ("Faster, more mistakes", "small"),
            ("Fastest, many mistakes", "base")]
# text, background and highlight colour as #RRGGBB[AA]
COLOURS = {
    "Gold": ("#1B2A4A", "#F2C14ECC", "#A4161A"),
    "Dark": ("#FFFFFF", "#000000AA", "#FFD23F"),
    "Light": ("#1A1A1A", "#FFFFFFDD", "#C1121F"),
    "Ocean": ("#FFFFFF", "#0B3C5DCC", "#FFD23F"),
}
MINE = ("Mine 1", "Mine 2")  # looks the user can change
MOVEMENTS = [("None", "none"), ("Colour the spoken word", "karaoke"), ("Words pop up", "pop")]
SIZES = [("Small", 14), ("Medium", 18), ("Large", 23)]
TITLE_SIZES = [("Small", 24), ("Medium", 32), ("Large", 42)]  # in the same order as SIZES
TITLE_PLACES = [("Top", 15), ("Middle", 50), ("Bottom", 85)]
EDGES = [("None", "none"), ("Outline", "outline"), ("Shadow", "shadow")]
SKIN_LEVELS = [("Gentle", "gentle"), ("Medium", "medium"), ("Strong", "strong")]
TITLE_SECONDS = 2.5
LISTEN_SECONDS = 8.1  # how much of the enhanced sound the preview plays
PLACES = [("Bottom", "bottom"), ("Middle", "center"), ("Top", "top")]


class Job(QObject):
    """A program running in the background."""
    line = Signal(str)
    done = Signal(bool, bytes, str)  # success, unread output, error messages

    def __init__(self, parent, command, by_line=False):
        super().__init__(parent)
        self.process = QProcess(self)
        self.errors = b""
        self.process.readyReadStandardError.connect(self._read_errors)
        if by_line:
            self.process.readyReadStandardOutput.connect(self._read_lines)
        self.process.finished.connect(self._finished)
        self.process.errorOccurred.connect(self._failed)
        self.process.start(command[0], command[1:])

    def _read_errors(self):
        # keep only the end, where the reason is
        self.errors = (self.errors + self.process.readAllStandardError().data())[-5000:]

    def _read_lines(self):
        while self.process.canReadLine():
            self.line.emit(self.process.readLine().data().decode("utf-8", "replace").strip())

    def _finished(self, code, status):
        self._read_errors()
        ok = code == 0 and status == QProcess.ExitStatus.NormalExit
        self.done.emit(ok, self.process.readAllStandardOutput().data(),
                       self.errors.decode("utf-8", "replace").strip())

    def _failed(self, error):
        if error == QProcess.ProcessError.FailedToStart:  # otherwise finished follows
            self.done.emit(False, b"", self.process.errorString())

    def cancel(self):
        self.blockSignals(True)
        self.process.kill()
        self.process.waitForFinished(3000)


class Preview(QLabel):
    """Shows a picture as large as possible without distorting it."""

    def __init__(self):
        super().__init__(alignment=Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(240, 240)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.picture = QPixmap()

    def show_picture(self, picture):
        self.picture = picture
        self.clear()
        self.resizeEvent(None)

    def resizeEvent(self, event):
        if not self.picture.isNull():
            self.setPixmap(self.picture.scaled(
                self.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))


DROP_LOOKS = {  # border and background
    "empty": ("2px dashed palette(mid)", "transparent"),
    "drop": ("4px solid palette(highlight)", "rgba(48, 140, 198, 50)"),
    "chosen": ("3px solid #2e9e4f", "rgba(46, 158, 79, 40)"),
}


def drop_look(widget, look, hover="palette(highlight)"):
    border, background = DROP_LOOKS[look]
    name = type(widget).__name__
    widget.setStyleSheet(
        f"{name} {{ border: {border}; border-radius: 12px; background: {background}; }}"
        f"{name}:hover, {name}:focus {{ border-color: {hover}; }}")


def clock(seconds):
    minutes, seconds = divmod(round(seconds), 60)
    return f"{minutes}:{seconds:02d}"


class DropArea(QPushButton):
    """A big button for choosing the first video. It changes as a whole, so that
    this is noticed even if another window covers most of it."""

    def __init__(self, text):
        super().__init__()
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.text = text
        self.label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.label.setStyleSheet("font-size: 15pt;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.addWidget(self.label)
        self.highlight(False)

    def highlight(self, on):
        drop_look(self, "drop" if on else "empty")
        self.label.setText(tr("Drop it here") if on else self.text)


TRIM_SLIDER = 5.0  # seconds the trim sliders cover; the number goes further
SHORTEST = 0.5     # seconds that remain of a trimmed video at least


class ClipTile(QPushButton):
    """One chosen video with its picture, name and length, and how much is cut
    off at its start and end. Clicking it chooses another video in its place;
    the small buttons move it or remove it."""
    trimmed = Signal(str, float)  # "cut_start" or "cut_end", seconds

    def __init__(self, clip, first, last):
        super().__init__()
        self.clip = clip
        self.setFixedWidth(270)
        self.setMinimumHeight(250)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setToolTip(clip["path"])
        self.picture = Preview()
        self.picture.setMinimumSize(1, 1)
        if clip["picture"]:
            self.picture.show_picture(clip["picture"])
        self.label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        for widget in (self.picture, self.label):  # clicks are for the tile
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        trims = QGridLayout()
        trims.setColumnStretch(1, 1)
        self.sliders, self.numbers = {}, {}
        for row, (which, text, tip) in enumerate((
                ("cut_start", "Start:", "Seconds left out at the start of this video"),
                ("cut_end", "End:", "Seconds left out at the end of this video"))):
            label = QLabel(tr(text))
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            slider = QSlider(Qt.Orientation.Horizontal, toolTip=tr(tip))
            slider.setRange(0, round(min(TRIM_SLIDER, clip["duration"] - SHORTEST) * 10))
            # the end is cut off from the right, as on a time line
            slider.setInvertedAppearance(which == "cut_end")
            number = QDoubleSpinBox(decimals=1, singleStep=0.1, suffix=" s", toolTip=tr(tip),
                                    locale=QLocale(interface_language()))
            number.setKeyboardTracking(False)
            slider.valueChanged.connect(lambda value, which=which: self._set(which, value / 10))
            number.valueChanged.connect(lambda value, which=which: self._set(which, value))
            trims.addWidget(label, row, 0)
            trims.addWidget(slider, row, 1)
            trims.addWidget(number, row, 2)
            self.sliders[which], self.numbers[which] = slider, number
        buttons = QHBoxLayout()
        self.earlier, self.remove, self.later = (
            QToolButton(text=text, toolTip=tr(tip), autoRaise=True)
            for text, tip in (("◀", "Move to the front"), ("✕", "Remove"), ("▶", "Move to the back")))
        self.earlier.setVisible(not (first and last))
        self.later.setVisible(not (first and last))
        self.earlier.setEnabled(not first)
        self.later.setEnabled(not last)
        buttons.addWidget(self.earlier)
        buttons.addStretch()
        buttons.addWidget(self.remove)
        buttons.addStretch()
        buttons.addWidget(self.later)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 6)
        layout.addWidget(self.picture, 1)
        layout.addWidget(self.label)
        layout.addLayout(trims)
        layout.addLayout(buttons)
        self.show_trims()
        self.highlight(False)

    def show_trims(self):
        """Show the clip's trims, and its length after them."""
        clip = self.clip
        for which, other in (("cut_start", "cut_end"), ("cut_end", "cut_start")):
            for widget in (self.sliders[which], self.numbers[which]):
                widget.blockSignals(True)
            # together they leave at least a little of the video
            self.numbers[which].setMaximum(max(clip["duration"] - SHORTEST - clip[other], 0))
            self.numbers[which].setValue(clip[which])
            self.sliders[which].setValue(round(clip[which] * 10))
            for widget in (self.sliders[which], self.numbers[which]):
                widget.blockSignals(False)
        name = os.path.basename(clip["path"])
        if len(name) > 34:
            name = f"{name[:20]}…{name[-12:]}"
        left = clip["duration"] - clip["cut_start"] - clip["cut_end"]
        length = (tr("{length} of {total}").format(length=clock(left), total=clock(clip["duration"]))
                  if clip["cut_start"] or clip["cut_end"] else clock(clip["duration"]))
        self.label.setText(f"<b>{html.escape(name)}</b> &nbsp;({length})<br><small>"
                           + tr("Click to choose another one") + "</small>")

    def _set(self, which, seconds):
        other = "cut_end" if which == "cut_start" else "cut_start"
        seconds = round(min(max(seconds, 0), self.clip["duration"] - SHORTEST - self.clip[other]), 1)
        if seconds != self.clip[which]:
            self.trimmed.emit(which, seconds)  # the window decides, and shows it
        else:
            self.show_trims()

    def highlight(self, on):
        drop_look(self, "drop" if on else "chosen", "palette(highlight)" if on else "#23793c")


CROSSFADE_MOST = 2.0  # seconds


def clip_length(clip):
    """Seconds of the video that remain after its trims."""
    return clip["duration"] - clip["cut_start"] - clip["cut_end"]


class Joint(QWidget):
    """Between two videos: how long they cross-fade, from a hard cut up to 2 seconds."""
    changed = Signal(float)

    def __init__(self, seconds, longest):
        super().__init__()
        tip = tr("Crossfade: picture and sound of the two videos blend into each other")
        self.setToolTip(tip)
        self.setFixedWidth(56)
        symbol = QLabel("⋈", alignment=Qt.AlignmentFlag.AlignCenter)
        symbol.setStyleSheet("font-size: 18pt;")
        self.slider = QSlider(Qt.Orientation.Vertical, toolTip=tip)
        self.slider.setRange(0, max(round(longest * 10), 1))
        self.slider.setEnabled(longest >= 0.1)
        self.slider.setValue(round(seconds * 10))
        self.value = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.slider.valueChanged.connect(lambda value: self._changed(value / 10))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 18, 0, 18)
        layout.addWidget(symbol)
        layout.addWidget(self.slider, 1, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.value)
        self.show_value(seconds)

    def show_value(self, seconds):
        self.slider.blockSignals(True)
        self.slider.setValue(round(seconds * 10))
        self.slider.blockSignals(False)
        self.value.setText(QLocale(interface_language()).toString(seconds, "f", 1) + "\u00a0s"
                           if seconds else tr("Cut"))

    def _changed(self, seconds):
        self.changed.emit(round(seconds, 1))


class AddTile(QPushButton):
    """The place for one more video, after the others."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(190)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        self.highlight(False)

    def highlight(self, on):
        drop_look(self, "drop" if on else "empty")
        self.label.setText(tr("Drop it here") if on else
                           "<span style='font-size: 26pt;'>+</span><br>" + tr("Add another video"))


class ColourButton(QPushButton):
    """Shows a colour and lets the user change it."""
    changed = Signal()

    def __init__(self, title):
        super().__init__()
        self.title = title
        self.clicked.connect(self._choose)

    def set_colour(self, colour):
        self.colour = colour
        # only for the button, not for the dialog that belongs to it
        self.setStyleSheet(f"ColourButton {{ background-color: {colour}; min-height: 20px; }}")

    def _choose(self):
        chosen = QColorDialog.getColor(QColor(self.colour), self, self.title)
        if chosen.isValid():
            self.set_colour(chosen.name())
            self.changed.emit()


def add_bundled_fonts():
    """Make the fonts that come with the program available, for the subtitles only.
    Only once, as every change refreshes the font lists of all windows."""
    if not getattr(add_bundled_fonts, "done", False):
        for name in sorted(os.listdir(FONTS)):
            if name.endswith((".ttf", ".otf")):
                QFontDatabase.addApplicationFont(os.path.join(FONTS, name))
        add_bundled_fonts.done = True


def combo(choices, current):
    box = QComboBox()
    for label, value in choices:
        box.addItem(tr(label), value)
    box.setCurrentIndex(max(box.findData(current), 0))
    return box


def language_choices():
    """Names of all spoken languages, the user's own ones first."""
    own = (QLocale.languageToCode(QLocale.system().language()), interface_language())
    names = [(language_name(code), code) for code in LANGUAGES if language_name(code)]

    def order(choice):
        plain = unicodedata.normalize("NFD", choice[0])  # sort ä like a
        return choice[1] not in own, plain
    return [("Detect automatically", "")] + sorted(names, key=order)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Auto Subtitle")
        self.resize(1000, 680)
        self.setAcceptDrops(True)
        self.settings = QSettings("auto_subtitle", "auto_subtitle")
        self.files = tempfile.TemporaryDirectory(prefix="auto_subtitle_")
        self.clips = []          # the chosen videos: path, duration, audio, picture
        self.video = None        # the video worked on: the chosen one, or all joined
        self.prepared = None     # how self.video was made: see _plan
        self.crossfades = []     # seconds between each two videos; 0 is a hard cut
        self.duration = 0
        self.job = None          # joining, recognition or saving
        self.still_jobs = {}     # pictures of the chosen videos, by path
        self.frame_job = None    # the picture where a trimmed video starts or ends
        self.frame_wanted = None  # (path, seconds) of the picture to show next
        self.frame_timer = QTimer(self, singleShot=True, interval=120)
        self.frame_timer.timeout.connect(self._render_frame)
        self.closed = False
        self.preview_job = None
        self.sound_job = None
        self.playing_row = None
        self.original = []       # cues as recognised
        self.cues = []           # cues with the user's corrections
        self.unsaved = False
        self.title_ready = False  # the title page has been prepared for this video
        self.title_loading = False
        self.audio = {}          # audio filters by (video, reduce noise, even out volume)
        self.audio_job = None    # measuring the sound for listening

        self.preview_timer = QTimer(self, singleShot=True, interval=200)
        self.preview_timer.timeout.connect(self._render_preview)

        self.pages = QStackedWidget()
        for page in (self._start_page(), self._busy_page(), self._edit_page()):
            self.pages.addWidget(page)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 14, 20, 16)
        layout.setSpacing(14)
        layout.addLayout(self._step_bar())
        layout.addWidget(self.pages, 1)
        self._show_step(1)

    # ---------------------------------------------------------------- pages

    def _step_bar(self):
        """The five steps at the top, which also lead to their pages."""
        self.interface = combo([(name, code) for code, name in INTERFACE_LANGUAGES.items()],
                               interface_language())
        self.interface.setToolTip("Language / Sprache")
        self.interface.activated.connect(self._change_language)
        row = QHBoxLayout()
        row.addSpacing(self.interface.sizeHint().width())  # keeps the steps in the middle
        row.addStretch()
        self.steps = []
        bold = QFont(self.font())
        bold.setBold(True)
        for number, title in enumerate(("Choose a video", "Check the text", "Pick a look",
                                           "Add a title", "Enhance"), 1):
            if number > 1:
                row.addWidget(QLabel("›"))
            button = QPushButton(f"{number}. {tr(title)}", flat=True, checkable=True, autoExclusive=True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            # room for the bold title, so that nothing moves when the step changes
            button.setMinimumWidth(QFontMetrics(bold).horizontalAdvance(button.text()) + 28)
            button.setStyleSheet(
                "QPushButton { border: none; border-radius: 6px; padding: 5px 10px; }"
                "QPushButton:checked { font-weight: bold; }"
                "QPushButton:disabled { color: gray; }"
                "QPushButton:hover:enabled, QPushButton:focus { background: palette(midlight); }")
            button.clicked.connect(lambda _, step=number: self._show_step(step))
            self.steps.append(button)
            row.addWidget(button)
        row.addStretch()
        row.addWidget(self.interface)
        return row

    def _change_language(self):
        """Continue in a new window, as all texts have to be replaced."""
        code = self.interface.currentData()
        if code == interface_language():
            return
        self._save_start_settings()
        self.settings.setValue("interface_language", code)
        set_interface_language(code)
        window = Window()
        window.restoreGeometry(self.saveGeometry())
        window.resize(self.width(), self.height())  # not every platform restores the size
        window.task.setCurrentIndex(self.task.currentIndex())
        window.more.setChecked(self.more.isChecked())
        if self.clips:
            window.crossfades = list(self.crossfades)
            window._set_clips(self.clips)
        if self.cues:
            if self.video and os.path.dirname(self.video) == self.files.name:
                # the joined video would be deleted with this window
                moved = os.path.join(window.files.name, os.path.basename(self.video))
                os.replace(self.video, moved)
                self.video = moved
            window.video, window.prepared, window.duration = self.video, self.prepared, self.duration
            window._fill_table(self.original)
            for row, cue in enumerate(self.cues):
                if cue is not self.original[row]:
                    window.table.item(row, 2).setText(cue["text"])
            window.unsaved = self.unsaved
            if self.title_ready:
                window._copy_title(self)
            window.table.setCurrentCell(self.table.currentRow(), 2)
            window._show_step(self.step)
        window.show()
        QApplication.instance().window = window  # keeps it alive
        self.unsaved = False  # nothing is lost
        self.close()
        self.deleteLater()

    def _start_page(self):
        self.drop = DropArea(tr("Drop a video here<br><br>or click to choose one"))
        self.drop.clicked.connect(lambda: self._browse())
        self.add_tile = AddTile()
        self.add_tile.clicked.connect(lambda: self._browse())
        self.tiles = []
        self.tile_row = QHBoxLayout()
        self.tile_row.setContentsMargins(0, 0, 0, 0)
        row_widget = QWidget()
        row_widget.setLayout(self.tile_row)
        scroll = QScrollArea(widgetResizable=True, frameShape=QScrollArea.Shape.NoFrame)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(row_widget)
        self.total = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        chosen = QWidget()
        chosen_layout = QVBoxLayout(chosen)
        chosen_layout.setContentsMargins(0, 0, 0, 0)
        chosen_layout.addWidget(scroll, 1)
        chosen_layout.addWidget(self.total)
        self.choice = QStackedWidget()
        self.choice.addWidget(self.drop)
        self.choice.addWidget(chosen)
        stored = self.settings.value
        self.language = combo(language_choices(), stored("language", ""))
        self.task = combo([("The language spoken", "transcribe"), ("English (translate)", "translate")],
                          "transcribe")
        self.accuracy = combo(ACCURACY, stored("accuracy", "turbo"))
        self.names = QLineEdit(stored("names", ""))
        self.names.setAcceptDrops(False)  # a video dropped here is meant for the window
        self.names.setPlaceholderText(tr("Optional, for example: Costa Rica, Tamarindo, pura vida"))
        form = QFormLayout()
        form.addRow(tr("&Language spoken in the video:"), self.language)
        form.addRow(tr("&Subtitles in:"), self.task)
        form.addRow(tr("&Accuracy:"), self.accuracy)
        form.addRow(tr("&Names and unusual words:"), self.names)
        self.start = QPushButton(tr("Create subtitles"), enabled=False)
        self.start.clicked.connect(self.recognise)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)
        layout.addWidget(self.choice, 1)
        layout.addLayout(form)
        layout.addLayout(self._buttons(None, self.start))
        return page

    def _busy_page(self):
        self.busy_text = QLabel(alignment=Qt.AlignmentFlag.AlignCenter, wordWrap=True)
        self.busy_bar = QProgressBar()
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.cancel)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addStretch()
        layout.addWidget(self.busy_text)
        layout.addWidget(self.busy_bar)
        layout.addWidget(cancel, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch()
        return page

    def _edit_page(self):
        self.picture = Preview()
        self.panels = QStackedWidget()
        self.panels.addWidget(self._text_panel())
        self.panels.addWidget(self._look_panel())
        self.panels.addWidget(self._title_panel())
        self.panels.addWidget(self._enhance_panel())
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(18)
        layout.addWidget(self.picture, 2)
        layout.addWidget(self.panels, 3)
        return page

    def _text_panel(self):
        hint = QLabel(tr("Double-click a line to correct it. To remove a line, delete its text."),
                      wordWrap=True)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["", tr("Time"), tr("Text")])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 40)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.currentCellChanged.connect(lambda *_: self.preview_timer.start())
        self.table.itemChanged.connect(self._text_changed)
        back = QPushButton(tr("Choose another video"))
        back.clicked.connect(lambda: self._show_step(1))
        forward = QPushButton(tr("Next: pick a look"))
        forward.clicked.connect(lambda: self._show_step(3))

        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(hint)
        layout.addWidget(self.table, 1)
        layout.addLayout(self._buttons(back, forward))
        return panel

    def _look_panel(self):
        stored = self.settings.value
        self.colour_set = QButtonGroup(self)
        colours = QGridLayout()
        for i, (name, (text, background, _)) in enumerate(COLOURS.items()):
            button = QPushButton(tr(name), checkable=True)
            button.setProperty("look", name)
            self._paint_tile(button, (text, background))
            self.colour_set.addButton(button)
            colours.addWidget(button, i // 2, i % 2)
        colours.addWidget(QLabel(tr("Mine:")), 2, 0, 1, 2)
        self.mine = [tuple(stored(f"mine{i}", "").split()) for i in (1, 2)]
        self.mine_buttons = []
        for i, name in enumerate(MINE):
            button = QPushButton(checkable=True)
            button.setProperty("look", name)
            self.colour_set.addButton(button)
            self.mine_buttons.append(button)
            colours.addWidget(button, 3, i)
            self._paint_mine(i)
        self.movement = combo(MOVEMENTS, stored("movement", "pop"))
        self.size = combo(SIZES, int(stored("size", 18)))
        self.place = combo(PLACES, stored("place", "bottom"))

        self.opacity = QSlider(Qt.Orientation.Horizontal, maximum=100, pageStep=10)
        self.opacity_text = QLabel(alignment=Qt.AlignmentFlag.AlignRight)
        self.opacity_text.setMinimumWidth(QFontMetrics(self.font()).horizontalAdvance("100 %"))
        self.opacity.valueChanged.connect(lambda value: self.opacity_text.setText(f"{value} %"))
        opacity = QHBoxLayout()
        for widget in (QLabel(tr("See-through")), self.opacity, QLabel(tr("Solid")), self.opacity_text):
            opacity.addWidget(widget)

        add_bundled_fonts()
        self.font_box = QFontComboBox()
        families = QFontDatabase.families()
        wanted = stored("font", DEFAULT_FONT)
        self.font_box.setCurrentFont(QFont(wanted if wanted in families else QFontInfo(self.font()).family()))
        self.text_colour = ColourButton(tr("Text colour"))
        self.box_colour = ColourButton(tr("Background colour"))
        self.spoken_colour = ColourButton(tr("Colour of the spoken word"))
        own_look = QWidget(visible=False)
        own = QFormLayout(own_look)
        own.setContentsMargins(0, 0, 0, 0)
        own.addRow(tr("Font:"), self.font_box)
        own.addRow(tr("Text:"), self.text_colour)
        own.addRow(tr("Background:"), self.box_colour)
        own.addRow(tr("Spoken word:"), self.spoken_colour)
        # where changes to the colours are kept
        self.kept = QLabel(wordWrap=True)
        self.keep_buttons = [QPushButton(tr(name)) for name in MINE]
        kept = QHBoxLayout()
        kept.addWidget(self.kept, 1)
        for i, button in enumerate(self.keep_buttons):
            button.clicked.connect(lambda _, i=i: self._keep_in(i, ask=True))
            kept.addWidget(button)
        own.addRow(kept)
        self.more = QToolButton(text=tr("My own colours and font"), checkable=True, autoRaise=True,
                                toolButtonStyle=Qt.ToolButtonStyle.ToolButtonTextBesideIcon,
                                arrowType=Qt.ArrowType.RightArrow)
        self.more.toggled.connect(own_look.setVisible)
        self.more.toggled.connect(lambda on: self.more.setArrowType(
            Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow))

        self.colour_set.buttonClicked.connect(self._tile_clicked)
        last = tuple(stored("colours", "").split())
        last = last if len(last) == 3 else COLOURS["Gold"]
        look = stored("look")
        if look is None:  # settings of an earlier version: find the look by its colours
            look = next((name for name, colours in COLOURS.items()
                         if [c[:7] for c in colours] == [c[:7] for c in last]), "")
        for button in self.colour_set.buttons():
            button.setChecked(button.property("look") == look and (look not in MINE
                              or len(self.mine[MINE.index(look)]) == 3))
        self._set_colours(last)
        self._update_kept()

        for box in (self.movement, self.size, self.place, self.font_box):
            box.currentIndexChanged.connect(lambda *_: self._look_changed())
        for button in (self.text_colour, self.box_colour, self.spoken_colour):
            button.changed.connect(self._own_colours)
        self.opacity.valueChanged.connect(lambda _: self._colours_changed())

        form = QFormLayout()
        form.addRow(tr("&Movement:"), self.movement)
        form.addRow(tr("&Size:"), self.size)
        form.addRow(tr("&Position:"), self.place)
        form.addRow(tr("&Background:"), opacity)
        form.labelForField(opacity).setBuddy(self.opacity)
        back = QPushButton(tr("Back to the text"))
        back.clicked.connect(lambda: self._show_step(2))
        forward = QPushButton(tr("Next: add a title"))
        forward.clicked.connect(lambda: self._show_step(4))

        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addLayout(colours)
        layout.addLayout(form)
        layout.addWidget(self.more)
        layout.addWidget(own_look)
        layout.addStretch()
        layout.addLayout(self._buttons(back, forward))
        return panel

    # ---------------------------------------------------------------- 4. title

    def _title_panel(self):
        stored = self.settings.value
        self.title_on = QCheckBox(tr("Show a title at the start"))
        self.title_on.setChecked(stored("title_on", True, type=bool))
        self.title_text = QPlainTextEdit(tabChangesFocus=True)
        self.title_text.setAcceptDrops(False)  # a video dropped here is meant for the window
        self.title_text.setFixedHeight(QFontMetrics(self.font()).lineSpacing() * 3 + 14)
        self.title_font = QFontComboBox()
        self.title_size = QSlider(Qt.Orientation.Horizontal, minimum=12, maximum=64)
        self.title_colour = ColourButton(tr("Colour of the title"))
        self.title_place = QSlider(Qt.Orientation.Horizontal, minimum=5, maximum=95)
        self.title_edge = combo(EDGES, "outline")
        self.title_edge_colour = ColourButton(tr("Colour of the outline or shadow"))
        self.title_edge_width = QSlider(Qt.Orientation.Horizontal, minimum=1, maximum=12)
        self.edge_width_label = QLabel()

        options = QWidget()
        form = QFormLayout(options)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow(tr("&Text:"), self.title_text)
        form.addRow(tr("&Font:"), self.title_font)
        size_row = self._steps_and_slider(TITLE_SIZES, self.title_size)
        form.addRow(tr("Si&ze:"), size_row)
        form.labelForField(size_row).setBuddy(self.title_size)
        form.addRow(tr("&Colour:"), self.title_colour)
        place_row = self._steps_and_slider(TITLE_PLACES, self.title_place)
        form.addRow(tr("&Position:"), place_row)
        form.labelForField(place_row).setBuddy(self.title_place)
        form.addRow(tr("&Edge:"), self.title_edge)
        form.addRow(tr("Edge colour:"), self.title_edge_colour)
        form.addRow(self.edge_width_label, self.title_edge_width)
        self.title_on.toggled.connect(options.setEnabled)
        options.setEnabled(self.title_on.isChecked())

        # where the font, size and colours come from for each new video
        self.title_from_look = QRadioButton(tr("the subtitle look"))
        from_last = QRadioButton(tr("the last used title style"))
        (self.title_from_look if stored("title_source", "look") == "look" else from_last).setChecked(True)
        source = QHBoxLayout()
        source.addWidget(QLabel(tr("Start the title with:")))
        source.addWidget(self.title_from_look)
        source.addWidget(from_last)
        source.addStretch()

        self.title_on.toggled.connect(self._title_switched)
        self.title_text.textChanged.connect(self.preview_timer.start)
        self.title_font.currentFontChanged.connect(lambda _: self._title_changed())
        for widget in (self.title_size, self.title_place, self.title_edge_width):
            widget.valueChanged.connect(lambda _: self._title_changed())
        self.title_edge.currentIndexChanged.connect(lambda _: self._title_changed())
        for button in (self.title_colour, self.title_edge_colour):
            button.changed.connect(self._title_changed)
        self.title_from_look.toggled.connect(self._title_source_changed)
        self._load_title_style()

        back = QPushButton(tr("Back to the look"))
        back.clicked.connect(lambda: self._show_step(3))
        forward = QPushButton(tr("Next: enhance"))
        forward.clicked.connect(lambda: self._show_step(5))
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        layout.addWidget(self.title_on)
        layout.addWidget(options)
        layout.addStretch()
        layout.addLayout(source)
        layout.addLayout(self._buttons(back, forward))
        return panel

    # ------------------------------------------------------------- 5. enhance

    def _enhance_panel(self):
        stored = self.settings.value
        self.smooth = QCheckBox(tr("Smooth skin"))
        self.smooth.setChecked(stored("enhance_skin", False, type=bool))
        self.skin_level = combo(SKIN_LEVELS, stored("enhance_skin_level", "gentle"))
        self.skin_level.setEnabled(self.smooth.isChecked())
        self.smooth.toggled.connect(self.skin_level.setEnabled)
        self.smooth.toggled.connect(lambda on: self.settings.setValue("enhance_skin", on))
        self.skin_level.currentIndexChanged.connect(
            lambda _: self.settings.setValue("enhance_skin_level", self.skin_level.currentData()))
        for signal in (self.smooth.toggled, self.skin_level.currentIndexChanged):
            signal.connect(lambda _: self.preview_timer.start())
        skin = QHBoxLayout()
        skin.addWidget(self.smooth)
        skin.addWidget(self.skin_level)
        skin.addStretch()

        # the end of the clip: fade out (cutting off is done on the first page, for each video)
        rows = []
        for name, label, default, lowest, highest in (("fade", "Fade out at the end:", 1.0, 0.2, 10),):
            box = QCheckBox(tr(label))
            box.setChecked(stored(f"enhance_{name}", False, type=bool))
            seconds = QDoubleSpinBox(decimals=1, singleStep=0.1, minimum=lowest, maximum=highest,
                                     suffix=" s", locale=QLocale(interface_language()))
            seconds.setValue(float(stored(f"enhance_{name}_seconds", default)))
            seconds.setEnabled(box.isChecked())
            box.toggled.connect(seconds.setEnabled)
            box.toggled.connect(lambda on, name=name: self.settings.setValue(f"enhance_{name}", on))
            seconds.valueChanged.connect(
                lambda value, name=name: self.settings.setValue(f"enhance_{name}_seconds", value))
            for signal in (box.toggled, seconds.valueChanged):
                signal.connect(lambda _: self._stop_sound())  # the measured sound may change
            row = QHBoxLayout()
            row.addWidget(box)
            row.addWidget(seconds)
            row.addStretch()
            rows.append(row)
            setattr(self, name, box)
            setattr(self, f"{name}_seconds", seconds)
        self.normalise = QCheckBox(tr("Even out the volume"))
        self.normalise.setChecked(stored("enhance_volume", True, type=bool))
        self.denoise = QCheckBox(tr("Reduce background noise"))
        self.denoise.setChecked(stored("enhance_noise", False, type=bool))
        self.listen = QPushButton(tr("Listen to {seconds} seconds").format(
            seconds=QLocale(interface_language()).toString(LISTEN_SECONDS, "g", 3)))
        self.listen.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
        self.listen.clicked.connect(self._listen_enhanced)
        for box, key in ((self.normalise, "enhance_volume"), (self.denoise, "enhance_noise")):
            box.toggled.connect(lambda on, key=key: self.settings.setValue(key, on))
            box.toggled.connect(lambda _: self._stop_sound())  # what plays is no longer chosen

        def explanation(text):
            label = QLabel(text, wordWrap=True)
            label.setContentsMargins(26, 0, 0, 6)  # below the text of the check box
            label.setStyleSheet("color: palette(placeholder-text);")
            return label
        back = QPushButton(tr("Back to the title"))
        back.clicked.connect(lambda: self._show_step(4))
        save = QPushButton(tr("Save video…"))
        save.clicked.connect(self._ask_where_to_save)
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(skin)
        layout.addWidget(explanation(tr(
            "Softens skin and fine wrinkles; hair, eyes and the background stay sharp. "
            "Saving takes longer.")))
        layout.addLayout(rows[0])
        layout.addWidget(explanation(tr("Picture and sound fade out to black and silence.")))
        layout.addWidget(self.normalise)
        layout.addWidget(explanation(tr(
            "Makes quiet videos louder and loud ones quieter, to the level that is usual on phones "
            "(−16\u00a0LUFS).")))
        layout.addWidget(self.denoise)
        layout.addWidget(explanation(tr(
            "Lowers steady noise such as wind, hum or traffic. Voices may sound a little thinner.")))
        layout.addSpacing(8)
        layout.addWidget(self.listen, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(explanation(tr("Plays the start of the speech as it will sound.")))
        layout.addStretch()
        layout.addLayout(self._buttons(back, save))
        return panel

    def _start(self):
        """Where the saved video starts in the video worked on, in seconds: the
        start of the first video is cut off when saving, as is the end of the last."""
        return self.clips[0]["cut_start"] if self.clips else 0

    def _end(self):
        """Where the saved video ends in the video worked on, in seconds."""
        return self.duration - (self.clips[-1]["cut_end"] if self.clips else 0)

    def _plan(self):
        """How the video worked on is made from the chosen ones."""
        return tuple(self._parts()), tuple(self.crossfades)

    def _parts(self):
        """The videos as joined: path, and what is cut off between them."""
        last = len(self.clips) - 1
        return [(clip["path"], clip["cut_start"] if i > 0 else 0, clip["cut_end"] if i < last else 0)
                for i, clip in enumerate(self.clips)]

    def _length(self):
        """How long the saved video is, in seconds."""
        return self._end() - self._start()

    def _fade(self):
        """How long the end fades out, or None."""
        return min(self.fade_seconds.value(), max(self._length(), 0)) if self.fade.isChecked() else None

    def _skin(self):
        """The level of skin smoothing, or None."""
        return self.skin_level.currentData() if self.smooth.isChecked() else None

    def _with_audio(self, then, saving=False):
        """Call then(filters) with the audio filters for the chosen enhancements,
        once they are known: evening out the volume needs measuring first."""
        key = (self.video, self.denoise.isChecked(), self.normalise.isChecked(), self._end(),
               self._start())
        if key in self.audio or not any(key[1:3]):
            return then(self.audio.get(key, []))
        job = Job(self, [sys.executable, "-m", "auto_subtitle.enhance", self.video,
                         *("1" if on else "0" for on in key[1:3]), f"{key[3]:.3f}", f"{key[4]:.3f}"])

        def done(ok, output, errors):
            if saving:
                self.job = None
            else:
                self.audio_job = None
            if not ok:
                if saving:
                    self._show_step(self.step)
                    self._problem(tr("The sound could not be measured."), errors)
                return self._stop_sound()
            self.audio[key] = [tuple(f) for f in json.loads(output)]
            then(self.audio[key])
        job.done.connect(done)
        if saving:
            self.job = job
        else:
            self.audio_job = job

    def _listen_enhanced(self):
        """Play the start of the speech with the enhancements, or stop."""
        playing = self.playing_row == "enhanced"
        self._stop_sound()
        if playing:
            return
        self.playing_row = "enhanced"
        self._set_play_icon("enhanced", QStyle.StandardPixmap.SP_MediaStop)
        self._with_audio(self._play_enhanced)

    def _play_enhanced(self, filters):
        if self.playing_row != "enhanced":  # stopped while measuring
            return
        spoken = [cue for cue in self.cues if cue["text"].strip() and cue["end"] > self._start()]
        start = max(spoken[0]["start"] - 0.2, self._start()) if spoken else self._start()
        start = max(min(start, self._end() - LISTEN_SECONDS), self._start())
        length = LISTEN_SECONDS
        if any(name == "loudnorm" for name, _ in filters):
            # loudnorm holds back 3 seconds, which ffplay drops at the end:
            # read further and cut the sound itself to the length
            filters, length = [*filters, ("atrim", {"duration": length})], length + 3.5
        self.sound_job = Job(self, [
            "ffplay", "-nodisp", "-autoexit", "-loglevel", "error", "-vn", "-ss", f"{start:.2f}",
            "-t", f"{length}", "-i", self.video, *(["-af", audio_filter_text(filters)] if filters else [])])
        self.sound_job.done.connect(self._stop_sound)

    @staticmethod
    def _steps_and_slider(steps, slider):
        """Buttons for the usual values, and a slider for everything in between."""
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        buttons = []
        for label, value in steps:
            button = QPushButton(tr(label), checkable=True)
            button.clicked.connect(lambda _, value=value: slider.setValue(value))
            buttons.append((button, value))
            row.addWidget(button)
        row.addWidget(slider, 1)

        def mark(current):
            for button, value in buttons:
                button.setChecked(value == current)
        slider.valueChanged.connect(mark)
        return row

    def _load_title_style(self):
        """Font, size, colours, position and edge: the last used ones, or those of the look."""
        stored = self.settings.value
        self.title_loading = True
        if self.title_from_look.isChecked():
            text, background, _ = self._colours()
            font = self.font_box.currentFont().family()
            size = TITLE_SIZES[max(self.size.currentIndex(), 0)][1]
            colour, edge_colour = text[:7], background[:7]
        else:
            font, size = stored("title_font", DEFAULT_FONT), int(stored("title_size", 32))
            colour, edge_colour = stored("title_colour", "#FFFFFF"), stored("title_edge_colour", "#1B2A4A")
        families = QFontDatabase.families()
        self.title_font.setCurrentFont(QFont(font if font in families else QFontInfo(self.font()).family()))
        self.title_size.setValue(size)
        self.title_colour.set_colour(colour)
        self.title_edge_colour.set_colour(edge_colour)
        self.title_place.setValue(int(stored("title_position", 50)))
        self.title_edge.setCurrentIndex(max(self.title_edge.findData(stored("title_edge", "outline")), 0))
        self.title_edge_width.setValue(int(stored("title_edge_width", 4)))
        self.title_loading = False
        self._title_changed(by_hand=False)

    def _prepare_title(self):
        """Fill in the title page for a new video."""
        self._load_title_style()
        self.title_text.setPlainText(filename(self.clips[0]["path"]))
        self.title_ready = True

    def _copy_title(self, other):
        """Take over the title page of another window, e.g. after a language switch."""
        self.title_loading = True
        self.title_on.setChecked(other.title_on.isChecked())
        self.title_text.setPlainText(other.title_text.toPlainText())
        self.title_font.setCurrentFont(other.title_font.currentFont())
        for mine, theirs in ((self.title_size, other.title_size), (self.title_place, other.title_place),
                             (self.title_edge_width, other.title_edge_width)):
            mine.setValue(theirs.value())
        self.title_edge.setCurrentIndex(other.title_edge.currentIndex())
        self.title_colour.set_colour(other.title_colour.colour)
        self.title_edge_colour.set_colour(other.title_edge_colour.colour)
        self.title_loading = False
        self.title_ready = True
        self._title_changed(by_hand=False)

    def _title_changed(self, by_hand=True):
        if self.title_loading:
            return
        edge = self.title_edge.currentData()
        self.edge_width_label.setText(tr("Distance:") if edge == "shadow" else tr("Thickness:"))
        for widget in (self.title_edge_colour, self.title_edge_width, self.edge_width_label):
            widget.setEnabled(edge != "none")
        if by_hand:  # remembered as the last used title style
            for key, value in (("font", self.title_font.currentFont().family()),
                               ("size", self.title_size.value()), ("colour", self.title_colour.colour),
                               ("position", self.title_place.value()), ("edge", edge),
                               ("edge_colour", self.title_edge_colour.colour),
                               ("edge_width", self.title_edge_width.value())):
                self.settings.setValue(f"title_{key}", value)
        self.preview_timer.start()

    def _title_switched(self, on):
        self.settings.setValue("title_on", on)
        self.preview_timer.start()

    def _title_source_changed(self):
        self.settings.setValue("title_source", "look" if self.title_from_look.isChecked() else "last")
        self._load_title_style()  # show the choice at once

    def _title(self):
        """The title as write_ass expects it, or None."""
        text = self.title_text.toPlainText().strip()
        if not self.title_on.isChecked() or not self.title_ready or not text:
            return None
        return {"text": text, "font": self.title_font.currentFont().family(),
                "size": self.title_size.value(), "colour": hex2ass(self.title_colour.colour),
                "position": self.title_place.value(), "edge": self.title_edge.currentData(),
                "edge_colour": hex2ass(self.title_edge_colour.colour),
                "edge_width": self.title_edge_width.value() / 2,
                "duration": min(TITLE_SECONDS, max(self._length(), 0.1))}

    def _buttons(self, back, forward):
        """The bottom row: going back on the left, the main action on the right."""
        row = QHBoxLayout()
        if back:
            row.addWidget(back)
        row.addStretch()
        forward.setDefault(True)
        forward.setStyleSheet("QPushButton { font-weight: bold; padding: 8px 22px; }")
        row.addWidget(forward)
        return row

    def _show_step(self, step):
        for number, button in enumerate(self.steps, 1):
            button.setEnabled(number == 1 or bool(self.cues))  # later steps need a text
            button.setChecked(number == step)
        self.interface.setEnabled(True)
        self.step = step
        self._stop_sound()
        self.pages.setCurrentIndex(0 if step == 1 else 2)
        if step >= 4 and not self.title_ready:
            self._prepare_title()
        if step > 1:
            self.panels.setCurrentIndex(step - 2)
            self.preview_timer.start()

    def _show_busy(self, text, fraction=None):
        self.busy_text.setText(text)
        self.busy_bar.setRange(0, 0 if fraction is None else 100)  # 0, 0 = "working"
        self.busy_bar.setValue(round((fraction or 0) * 100))
        self.pages.setCurrentIndex(1)
        for widget in (*self.steps, self.interface):
            widget.setEnabled(False)

    def _problem(self, text, details=""):
        box = QMessageBox(QMessageBox.Icon.Warning, "Auto Subtitle", text, parent=self)
        if details:
            box.setDetailedText(details)
        box.exec()

    # ------------------------------------------------------- 1. choose video

    def _drop_target(self, event):
        """The tile a video is dragged onto, or the place for one more."""
        widget = self.childAt(event.position().toPoint())
        while widget and not isinstance(widget, ClipTile):
            widget = widget.parentWidget()
        return widget or (self.add_tile if self.clips else self.drop)

    def _highlight(self, target):
        for widget in (self.drop, self.add_tile, *self.tiles):
            widget.highlight(widget is target)

    def dragEnterEvent(self, event):
        # the whole first page accepts videos, as the window may be partly covered
        if self.pages.currentIndex() == 0 and any(u.isLocalFile() for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self._highlight(self._drop_target(event))

    def dragMoveEvent(self, event):
        event.acceptProposedAction()
        self._highlight(self._drop_target(event))

    def dragLeaveEvent(self, event):
        self._highlight(None)

    def dropEvent(self, event):
        event.acceptProposedAction()
        target = self._drop_target(event)
        at = self.tiles.index(target) if target in self.tiles else None
        # several at once in the order of their names, which for phone videos is the time filmed
        paths = sorted((u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()),
                       key=lambda path: os.path.basename(path).lower())
        # the file manager is blocked until this method returns, so continue afterwards
        QTimer.singleShot(0, lambda: self._dropped(paths, at))

    def _dropped(self, paths, at):
        self._highlight(None)
        self.raise_()
        self.activateWindow()
        QApplication.alert(self)  # if the desktop doesn't allow that, at least the taskbar blinks
        self.add_videos(paths, at)

    def _browse(self, at=None):
        """Choose videos to add, or with `at`, one to replace the video there."""
        patterns = " ".join(f"*{s} *{s.upper()}" for s in VIDEO_FILES)
        folder = self.settings.value("folder", os.path.expanduser("~"))
        kinds = f"{tr('Videos')} ({patterns});;{tr('All files')} (*)"
        if at is None:
            paths, _ = QFileDialog.getOpenFileNames(self, tr("Choose a video"), folder, kinds)
        else:
            path, _ = QFileDialog.getOpenFileName(self, tr("Choose a video"), folder, kinds)
            paths = [path] if path else []
        if paths:
            self.add_videos(sorted(paths, key=lambda path: os.path.basename(path).lower()), at)

    def choose_video(self, path):
        """Start afresh with this one video."""
        self.add_videos([path], replace_all=True)

    def _probe(self, path):
        """The video as a clip, or None after telling why it can't be used."""
        try:
            info = ffmpeg.probe(path)
            kinds = {stream["codec_type"] for stream in info["streams"]}
            seconds = float(info["format"]["duration"])
        except (ffmpeg.Error, KeyError, ValueError):
            kinds = set()
        if "video" not in kinds:
            self._problem(tr("“{name}” is not a video that can be opened.").format(
                name=os.path.basename(path)))
            return None
        known = next((clip for clip in self.clips if clip["path"] == path), None)
        return {"path": path, "duration": seconds, "audio": "audio" in kinds,
                "picture": known["picture"] if known else None,
                "cut_start": known["cut_start"] if known else 0,
                "cut_end": known["cut_end"] if known else 0}

    def add_videos(self, paths, at=None, replace_all=False):
        """Add videos at the end, or with `at`, in place of the video there."""
        clips = [clip for clip in map(self._probe, paths) if clip]
        if not clips:
            return
        if replace_all:
            chosen = clips
        elif at is None:
            chosen = self.clips + clips
        else:
            chosen = self.clips[:at] + clips + self.clips[at + 1:]
        self.settings.setValue("folder", os.path.dirname(clips[-1]["path"]))
        if self._set_clips(chosen):
            self.start.setFocus()

    def _move_clip(self, index, step):
        chosen = list(self.clips)
        chosen[index], chosen[index + step] = chosen[index + step], chosen[index]
        self._set_clips(chosen)

    def _remove_clip(self, index):
        self._set_clips(self.clips[:index] + self.clips[index + 1:])

    def _set_clips(self, clips):
        """Show these videos as chosen; False if the user keeps the previous ones."""
        paths = [clip["path"] for clip in clips]
        last = float(self.settings.value("crossfade", 0))  # new joints are like the last one set
        if paths != [clip["path"] for clip in self.clips]:
            previous, self.clips = (self.clips, self.crossfades), clips
            self.crossfades = (self.crossfades + [last] * len(clips))[:max(len(clips) - 1, 0)]
            if not self._text_still_fits():
                self.clips, self.crossfades = previous
                return False
            self.title_ready = False  # the title starts afresh, from the first video's name
        self.clips = clips
        self.crossfades = (self.crossfades + [last] * len(clips))[:max(len(clips) - 1, 0)]
        self._limit_crossfades()
        self._show_clips()
        for clip in clips:
            if not clip["picture"] and clip["path"] not in self.still_jobs:
                # not the very first picture, which is often black
                job = Job(self, preview(clip["path"], min(1, clip["duration"] / 2), height=480).compile()
                          + ["-loglevel", "error"])
                job.done.connect(lambda ok, png, _, path=clip["path"]: self._still_ready(path, ok, png))
                self.still_jobs[clip["path"]] = job
        self.start.setEnabled(bool(clips))
        return True

    def _text_still_fits(self):
        """Whether the recognised text belongs to the videos as now chosen; if
        not, it is discarded, unless the user keeps the corrections. False then."""
        if not self.cues or self._plan() == self.prepared:
            return True
        if not self._may_discard():
            return False
        self.original, self.cues, self.unsaved = [], [], False
        self._show_step(1)
        return True

    def _limit_crossfades(self):
        """No crossfade longer than half of either video."""
        self.crossfades = [min(seconds, self._longest_crossfade(i))
                           for i, seconds in enumerate(self.crossfades)]

    def _longest_crossfade(self, joint):
        before, after = self.clips[joint], self.clips[joint + 1]
        return max(min(CROSSFADE_MOST, clip_length(before) / 2, clip_length(after) / 2) // 0.1 / 10, 0)

    def _crossfade(self, joint, seconds):
        previous = self.crossfades[joint]
        self.crossfades[joint] = seconds
        if self._text_still_fits():
            self.settings.setValue("crossfade", seconds)
        else:
            self.crossfades[joint] = previous
        self.joints[joint].show_value(self.crossfades[joint])
        self._show_total()

    def _trim(self, index, which, seconds):
        """Cut off this much at the start or end of a video."""
        clip = self.clips[index]
        previous = clip[which], list(self.crossfades)
        clip[which] = seconds
        self._limit_crossfades()  # a shorter video allows only a shorter crossfade
        if not self._text_still_fits():
            clip[which], self.crossfades = previous
        tile = self.tiles[index]
        tile.show_trims()
        if self.crossfades != previous[1] or clip[which] != previous[0]:
            for joint in (index - 1, index):
                if 0 <= joint < len(self.joints):
                    self._replace_joint(joint)
        self._show_total()
        if clip[which] != previous[0]:
            # the picture where the video now starts or ends
            at = clip["cut_start"] if which == "cut_start" else clip["duration"] - clip["cut_end"] - 0.1
            self.frame_wanted = (clip["path"], max(at, 0))
            self.frame_timer.start()

    def _render_frame(self):
        if self.frame_job:  # still busy with the previous one
            return self.frame_timer.start()
        path, seconds = self.frame_wanted
        self.frame_job = Job(self, preview(path, seconds, height=480).compile() + ["-loglevel", "error"])
        self.frame_job.done.connect(lambda ok, png, _: self._frame_ready(path, ok, png))

    def _frame_ready(self, path, ok, png):
        self.frame_job = None
        self._still_ready(path, ok, png)

    def _show_total(self):
        left = sum(map(clip_length, self.clips)) - sum(self.crossfades)
        self.total.setText(tr("{count} videos, together {length}").format(
            count=len(self.clips), length=clock(left)) if len(self.clips) > 1 else "")

    def _new_joint(self, joint):
        widget = Joint(self.crossfades[joint], self._longest_crossfade(joint))
        widget.changed.connect(lambda seconds: self._crossfade(joint, seconds))
        return widget

    def _replace_joint(self, joint):
        """A new slider between two videos, as its range has changed."""
        widget = self._new_joint(joint)
        self.tile_row.replaceWidget(self.joints[joint], widget)
        self.joints[joint].hide()
        self.joints[joint].deleteLater()
        self.joints[joint] = widget

    def _show_clips(self):
        while self.tile_row.count():
            item = self.tile_row.takeAt(0)
            if item.widget() and item.widget() is not self.add_tile:
                item.widget().hide()  # at once, not only when it is deleted
                item.widget().deleteLater()
        self.tiles, self.joints = [], []
        self.tile_row.addStretch()
        for index, clip in enumerate(self.clips):
            if index:
                self.joints.append(self._new_joint(index - 1))
                self.tile_row.addWidget(self.joints[-1])
            tile = ClipTile(clip, index == 0, index == len(self.clips) - 1)
            tile.clicked.connect(lambda _, index=index: self._browse(index))
            tile.earlier.clicked.connect(lambda _, index=index: self._move_clip(index, -1))
            tile.later.clicked.connect(lambda _, index=index: self._move_clip(index, 1))
            tile.remove.clicked.connect(lambda _, index=index: self._remove_clip(index))
            tile.trimmed.connect(lambda which, seconds, index=index: self._trim(index, which, seconds))
            self.tiles.append(tile)
            self.tile_row.addWidget(tile)
        self.tile_row.addWidget(self.add_tile)
        self.tile_row.addStretch()
        self._show_total()
        self.choice.setCurrentIndex(1 if self.clips else 0)

    def _still_ready(self, path, ok, png):
        self.still_jobs.pop(path, None)
        picture = QPixmap()
        if ok and picture.loadFromData(png):
            for clip, tile in zip(self.clips, self.tiles):
                if clip["path"] == path:
                    clip["picture"] = picture
                    tile.picture.show_picture(picture)

    def _save_start_settings(self):
        for key, value in (("language", self.language.currentData()), ("names", self.names.text()),
                           ("accuracy", self.accuracy.currentData())):
            self.settings.setValue(key, value)

    def recognise(self):
        if not self._may_discard():
            return
        if not any(clip["audio"] for clip in self.clips):
            return self._problem(tr("This video has no sound, so there is nothing to write down.")
                                 if len(self.clips) == 1 else
                                 tr("These videos have no sound, so there is nothing to write down."))
        self._save_start_settings()
        plan = self._plan()
        parts = self._parts()
        if self.video and plan == self.prepared:
            return self._recognise_speech()
        self.audio = {}  # measured for another video
        if len(parts) == 1:
            self.video, self.prepared, self.duration = parts[0][0], plan, self.clips[0]["duration"]
            return self._recognise_speech()
        self.video = None
        self._show_busy(tr("Joining the videos…"), 0)
        try:
            command, joined = join_command(parts, self.files.name, self.crossfades)
        except (ffmpeg.Error, OSError, StopIteration) as error:
            self._show_step(1)
            return self._problem(tr("The videos could not be joined. Is there enough free space?"),
                                 str(error))
        total = sum(clip["duration"] - start - end for clip, (_, start, end) in zip(self.clips, parts))
        total -= sum(self.crossfades)
        self.job = Job(self, command, by_line=True)
        self.job.line.connect(lambda line: self._joining_message(line, total))
        self.job.done.connect(lambda ok, _, errors: self._joined(ok, errors, plan, joined))

    def _joining_message(self, line, total):
        key, _, value = line.partition("=")
        if key == "out_time_us" and value.isdigit():
            self._show_busy(tr("Joining the videos…"), min(int(value) / 1e6 / total, 1))

    def _joined(self, ok, errors, plan, joined):
        self.job = None
        if ok:
            try:
                self.duration = float(ffmpeg.probe(joined)["format"]["duration"])
            except (ffmpeg.Error, KeyError, ValueError):
                ok = False
        if not ok:
            self._show_step(1)
            return self._problem(tr("The videos could not be joined. Is there enough free space?"),
                                 errors)
        self.video, self.prepared = joined, plan
        self._recognise_speech()

    def _recognise_speech(self):
        options = {
            "video": self.video, "model": self.accuracy.currentData(),
            "task": self.task.currentData(), "language": self.language.currentData() or None,
            "initial_prompt": self.names.text().strip() or None}
        self._show_busy(tr("Getting ready…"))
        self.stage, self.segments, self.reason = "start", None, ""
        self.job = Job(self, [sys.executable, "-m", "auto_subtitle.worker", json.dumps(options)],
                       by_line=True)
        self.job.line.connect(self._recognition_message)
        self.job.done.connect(self._recognised)

    def _recognition_message(self, line):
        message = json.loads(line)
        if "stage" in message:
            self.stage = message["stage"]
            self._show_busy({
                "start": tr("Getting ready…"),
                "download": tr("Downloading the speech recognition. This can take a while, "
                               "but is only necessary once."),
                "listen": tr("Listening and writing down the text…"),
            }[self.stage], message["fraction"])
        self.segments = message.get("segments", self.segments)
        self.reason = message.get("error", self.reason)

    def _recognised(self, ok, _, errors):
        self.job = None
        if not ok or self.segments is None:
            self._show_step(1)
            return self._problem(
                tr("The speech recognition could not be downloaded. Please check your internet "
                   "connection and try again.") if self.stage == "download" or "Hub" in self.reason
                or "Connect" in self.reason else
                tr("The text could not be recognised. Perhaps the computer ran out of memory. "
                   "A faster setting for “Accuracy” needs less."), f"{self.reason}\n\n{errors}".strip())

        # as many letters per line as fit at medium size: 24 for upright phone videos
        width, height = video_size(self.video)
        cues = split_segments(self.segments, 1, max(12, min(42, round(42.7 * width / height))))
        if not cues:
            self._show_step(1)
            return self._problem(tr("No speech was found in this video."))
        self._fill_table(cues)
        self.unsaved = False
        self._show_step(2)

    def cancel(self):
        if self.job:
            self.job.cancel()
            self.job = None
            self._remove_unfinished()  # if saving was cancelled
        self._show_step(self.step)

    # --------------------------------------------------------- 2. check text

    def _fill_table(self, cues):
        self.original, self.cues = cues, list(cues)
        self.table.blockSignals(True)
        self.table.setRowCount(len(cues))
        for row, cue in enumerate(cues):
            minutes, seconds = divmod(int(cue["start"]), 60)
            time = QTableWidgetItem(f"{minutes}:{seconds:02d}")
            time.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
            self.table.setItem(row, 1, time)
            self.table.setItem(row, 2, QTableWidgetItem(cue["text"].strip()))
            play = QPushButton(flat=True, toolTip=tr("Listen to this line"))
            play.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_MediaPlay))
            play.setCursor(Qt.CursorShape.PointingHandCursor)
            play.clicked.connect(lambda _, row=row: self._listen(row))
            self.table.setCellWidget(row, 0, play)
        self.table.setCurrentCell(0, 2)
        self.table.blockSignals(False)
        self.picture.show_picture(QPixmap())
        self._render_preview()

    def _text_changed(self, item):
        # always start from the recognised words, which have the real timing
        self.cues[item.row()] = retype_cue(self.original[item.row()], item.text())
        self.unsaved = True
        self.preview_timer.start()

    def _listen(self, row):
        """Play a line, or stop if it is already playing."""
        playing = self.playing_row
        self._stop_sound()
        self.table.setCurrentCell(row, 2)
        if playing == row:
            return
        cue = self.original[row]
        start = max(cue["start"] - 0.2, 0)
        self.playing_row = row
        self._set_play_icon(row, QStyle.StandardPixmap.SP_MediaStop)
        self.sound_job = Job(self, [
            "ffplay", "-nodisp", "-autoexit", "-loglevel", "error", "-vn", "-ss", f"{start:.2f}",
            "-t", f"{cue['end'] - start + 0.3:.2f}", "-i", self.video])
        self.sound_job.done.connect(self._stop_sound)

    def _stop_sound(self):
        for job in (self.sound_job, self.audio_job):
            if job:
                job.cancel()
        if self.playing_row is not None:
            self._set_play_icon(self.playing_row, QStyle.StandardPixmap.SP_MediaPlay)
        self.sound_job = self.audio_job = self.playing_row = None

    def _set_play_icon(self, row, icon):
        button = self.listen if row == "enhanced" else self.table.cellWidget(row, 0)
        button.setIcon(self.style().standardIcon(icon))

    def _may_discard(self):
        if not self.unsaved:
            return True
        return QMessageBox.question(
            self, "Auto Subtitle", tr("Your corrections are not saved in a video yet. Discard them?"),
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Discard

    # --------------------------------------------------------- 3. pick a look

    def _set_colours(self, colours):
        """Use text, background and highlight colour as #RRGGBB[AA]."""
        for button, colour in zip((self.text_colour, self.box_colour, self.spoken_colour), colours):
            button.set_colour(colour[:7])
        self.opacity.setValue(round(int(colours[1][7:] or "FF", 16) / 2.55))
        self._colours_changed()

    def _colours(self):
        return (self.text_colour.colour,
                f"{self.box_colour.colour}{round(self.opacity.value() * 2.55):02X}",
                self.spoken_colour.colour)

    def _colours_changed(self):
        colours = self._colours()
        self.settings.setValue("colours", " ".join(colours))
        look = self._selected_look()
        if look in MINE:  # a changeable look changes along
            self._store_mine(MINE.index(look), colours)
        self.preview_timer.start()

    def _own_colours(self):
        """A colour was chosen by hand."""
        if self._selected_look() not in MINE:  # no longer one of the fixed looks
            self.colour_set.setExclusive(False)  # otherwise one button has to stay selected
            for button in self.colour_set.buttons():
                button.setChecked(False)
            self.colour_set.setExclusive(True)
        self._colours_changed()
        self._update_kept()

    def _selected_look(self):
        button = self.colour_set.checkedButton()
        return button.property("look") if button else None

    def _tile_clicked(self, button):
        look = button.property("look")
        if look in COLOURS:
            self._set_colours(COLOURS[look])
        elif len(self.mine[MINE.index(look)]) == 3:
            self._set_colours(self.mine[MINE.index(look)])
        else:  # an empty one starts with the colours shown
            self._keep_in(MINE.index(look))
            self.more.setChecked(True)
        self._update_kept()

    def _keep_in(self, i, ask=False):
        """Keep the colours shown as one of the changeable looks, and select it."""
        if ask and len(self.mine[i]) == 3 and QMessageBox.question(
                self, "Auto Subtitle", tr("Replace “{name}” with these colours?").format(
                    name=tr(MINE[i]))) != QMessageBox.StandardButton.Yes:
            return
        self._store_mine(i, self._colours())
        self.mine_buttons[i].setChecked(True)
        self._update_kept()

    def _store_mine(self, i, colours):
        self.mine[i] = tuple(colours)
        self.settings.setValue(f"mine{i + 1}", " ".join(colours))
        self._paint_mine(i)

    def _update_kept(self):
        """Say where changes to the colours are kept."""
        look = self._selected_look()
        self.settings.setValue("look", look or "")
        if look in MINE:
            self.kept.setText(tr("Changes are kept in “{name}”.").format(name=tr(look)))
        else:
            self.kept.setText("" if look else tr("Not kept as a look. Keep in:"))
        self.kept.setVisible(bool(self.kept.text()))
        for button in self.keep_buttons:
            button.setVisible(look is None)

    @staticmethod
    def _paint_tile(button, colours):
        text, background = colours[0], colours[1][:7]
        button.setStyleSheet(
            f"QPushButton {{ color: {text}; background: {background}; font-weight: bold;"
            "  border: 3px solid transparent; border-radius: 8px; padding: 12px; }"
            "QPushButton:checked { border-color: palette(highlight); }")

    def _paint_mine(self, i):
        button = self.mine_buttons[i]
        if len(self.mine[i]) == 3:
            button.setText(tr(MINE[i]))
            self._paint_tile(button, self.mine[i])
        else:
            button.setText(f"+ {tr(MINE[i])}")
            button.setStyleSheet(
                "QPushButton { border: 2px dashed palette(mid); border-radius: 8px; padding: 13px; }"
                "QPushButton:hover, QPushButton:focus { border-color: palette(highlight); }")

    def _look_changed(self):
        for key, value in (("movement", self.movement.currentData()), ("size", self.size.currentData()),
                           ("place", self.place.currentData()),
                           ("font", self.font_box.currentFont().family())):
            self.settings.setValue(key, value)
        self.preview_timer.start()

    def _save_subtitles(self, name, cues, title=None, start=0):
        text, background, highlight = map(hex2ass, self._colours())
        style = {
            "font": self.font_box.currentFont().family(), "font_size": self.size.currentData(),
            "font_colour": text, "background_colour": background, "highlight_colour": highlight,
            "alignment": POSITIONS[self.place.currentData()]}
        path = os.path.join(self.files.name, name)
        save_ass(self.video, [c for c in cues if c["text"].strip()], path, style,
                 self.movement.currentData(), title, start=start)
        return path

    def _render_preview(self):
        if self.closed or not self.cues or self.pages.currentIndex() == 0:
            return
        if self.preview_job:  # still busy with the previous one
            return self.preview_timer.start()
        start = 0
        if self.step >= 4:  # the title fully visible, with the subtitles of that moment
            start = min(self._start(), max(self.duration - 0.2, 0))
            time = start + min(1.0, max(self._length(), 0) / 2)
            subtitles = self._save_subtitles("preview.ass", self.cues, self._title(), start)
        else:
            cue = self.cues[max(self.table.currentRow(), 0)]
            # the moment at which the whole line is visible, animations included
            time = min(max(cue["end"], cue["start"] + 0.2), max(self.duration - 0.2, 0))
            subtitles = self._save_subtitles("preview.ass", [{**cue, "end": cue["end"] + 1}])
        self.preview_job = Job(self, preview(self.video, time, subtitles, skin=self._skin(),
                                             start=start).compile()
                               + ["-loglevel", "error"])
        self.preview_job.done.connect(self._preview_ready)

    def _preview_ready(self, ok, png, errors):
        self.preview_job = None
        picture = QPixmap()
        if ok and picture.loadFromData(png):
            self.picture.show_picture(picture)

    # ---------------------------------------------------------------- saving

    def _ask_where_to_save(self):
        first = self.clips[0]["path"]
        path, _ = QFileDialog.getSaveFileName(
            self, tr("Save the video with subtitles"),
            os.path.join(os.path.dirname(first), tr("{name} with subtitles").format(
                name=filename(first)) + ".mp4"), f"{tr('Video')} (*.mp4)")
        if path:
            self.save(path if path.lower().endswith(".mp4") else path + ".mp4")

    def save(self, path):
        if os.path.exists(path) and any(os.path.samefile(path, clip["path"]) for clip in self.clips):
            return self._problem(tr("Please choose another name, so that your original video is kept."))
        if not any(cue["text"].strip() for cue in self.cues):
            return self._problem(tr("All lines are empty, so there are no subtitles to save."))
        if self._length() < 0.5:
            return self._problem(tr("Nothing would be left of the video. Please cut off less."))
        self.target = path
        # an unfinished video must not look like a finished one, or replace one
        self.unfinished = os.path.join(os.path.dirname(path), f".{filename(path)}.unfinished.mp4")
        if self.normalise.isChecked():
            self._show_busy(tr("Measuring the volume…"))
        self._with_audio(self._encode, saving=True)

    def _encode(self, audio_filters):
        command = encode(self.video, self._save_subtitles("final.ass", self.cues, self._title(),
                                                          self._start()),
                         self.unfinished, preset="veryfast",
                         audio_filters=audio_filters, skin=self._skin(),
                         end=self._end() if self.clips[-1]["cut_end"] else None,
                         fade=self._fade(), start=self._start()).compile(overwrite_output=True)
        self._show_busy(tr("Saving the video…"), 0)
        self.job = Job(self, command + ["-loglevel", "error", "-progress", "pipe:1"], by_line=True)
        self.job.line.connect(self._saving_message)
        self.job.done.connect(self._saved)

    def _saving_message(self, line):
        key, _, value = line.partition("=")
        if key == "out_time_us" and value.isdigit():
            self._show_busy(tr("Saving the video…"), min(int(value) / 1e6 / self._length(), 1))

    def _saved(self, ok, _, errors):
        self.job = None
        self._show_step(5)
        if ok:
            try:
                os.replace(self.unfinished, self.target)
            except OSError as error:
                ok, errors = False, str(error)
        if not ok:
            self._remove_unfinished()
            return self._problem(tr("The video could not be saved. Is there enough free space, and "
                                    "are you allowed to save in this folder?"), errors)
        self.unsaved = False
        box = QMessageBox(QMessageBox.Icon.Information, "Auto Subtitle",
                          tr("Done! Your video was saved as\n“{name}”.").format(
                              name=os.path.basename(self.target)), parent=self)
        watch = box.addButton(tr("Watch it"), QMessageBox.ButtonRole.AcceptRole)
        folder = box.addButton(tr("Open the folder"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(tr("Close"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() in (watch, folder):
            QDesktopServices.openUrl(QUrl.fromLocalFile(
                self.target if box.clickedButton() is watch else os.path.dirname(self.target)))

    def _remove_unfinished(self):
        if getattr(self, "unfinished", None) and os.path.exists(self.unfinished):
            os.remove(self.unfinished)

    def closeEvent(self, event):
        if not self._may_discard():
            return event.ignore()
        if self.job:
            self.cancel()
        self._stop_sound()
        self.closed = True  # its files are about to be deleted
        self.preview_timer.stop()
        self.frame_timer.stop()
        for job in (self.preview_job, self.frame_job, *self.still_jobs.values()):
            if job:
                job.cancel()
        self.files.cleanup()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setDesktopFileName("auto-subtitle")  # connects the window to its menu entry
    app.setWindowIcon(QIcon.fromTheme("auto-subtitle"))
    set_interface_language(QSettings("auto_subtitle", "auto_subtitle").value("interface_language"))
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        QMessageBox.critical(None, "Auto Subtitle",
                             tr("The program “ffmpeg” is missing. Please install it first."))
        sys.exit(1)
    app.window = window = Window()
    window.show()
    if len(app.arguments()) > 1:  # e.g. "Open with" in the file manager
        window.add_videos([os.path.abspath(path) for path in app.arguments()[1:]])
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
