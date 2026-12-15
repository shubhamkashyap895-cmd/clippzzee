"""Main window (PySide6)."""
import os
import sys
import tempfile
import traceback

from PySide6.QtCore import QRectF, QSettings, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QHeaderView,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton, QSlider, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QAbstractItemView,
)

from . import APP_NAME, facecam as fc, pipeline, theme
from .render import LAYOUTS, render_clip
from .subtitles import build_ass  # noqa: F401  (kept importable for packaging)

FAST = "Fast (audio only, no subtitles)"
MODELS = [FAST, "Smart: base", "Smart: small", "Smart: medium", "Smart: large-v3-turbo"]


def work_dir() -> str:
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return os.path.join(base, APP_NAME, "work")


def default_out() -> str:
    return os.path.join(os.path.expanduser("~"), "Videos", APP_NAME)


def fmt_t(sec: float) -> str:
    m, s = divmod(max(sec, 0), 60)
    h, m = divmod(int(m), 60)
    return f"{h}:{m:02d}:{s:04.1f}" if h else f"{m}:{s:04.1f}"


def parse_t(text: str):
    try:
        parts = [float(p) for p in text.strip().split(":")]
    except ValueError:
        return None
    sec = 0.0
    for p in parts:
        sec = sec * 60 + p
    return sec


class Switch(QCheckBox):
    """Small iOS-style toggle."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.accent = QColor("#7c5cff")
        self.track = QColor("#3a4150")

    def sizeHint(self):
        return QSize(52 + self.fontMetrics().horizontalAdvance(self.text()), 28)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        p.setPen(Qt.NoPen)
        p.setBrush(self.accent if on else self.track)
        p.drawRoundedRect(QRectF(0, 4, 40, 20), 10, 10)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(22 if on else 2, 6, 16, 16))
        p.setPen(self.palette().color(QPalette.WindowText))
        p.drawText(QRectF(50, 0, self.width() - 50, 28), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class Worker(QThread):
    progress = Signal(float, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(lambda f, m="": self.progress.emit(float(f), str(m))))
        except Exception as e:  # surface any pipeline error in the UI
            traceback.print_exc()
            self.failed.emit(str(e) or e.__class__.__name__)


def card(title=None):
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(18, 16, 18, 16)
    lay.setSpacing(12)
    if title:
        t = QLabel(title.upper())
        t.setObjectName("cardTitle")
        lay.addWidget(t)
    return f, lay


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1180, 780)
        self.settings = QSettings(APP_NAME, APP_NAME)
        self.dark = self.settings.value("dark", True, type=bool)
        self.state = None  # analysis result
        self.clips = []
        self.worker = None
        self.preview_worker = None
        self.preview_dirty = False
        self.frame_cache = {}
        self.preview_dir = tempfile.mkdtemp(prefix="sf_prev_")
        self._build()
        self.apply_theme()

        self.preview_timer = QTimer(self, singleShot=True, interval=250)
        self.preview_timer.timeout.connect(self.refresh_preview)

    # ---------- layout ----------
    def _build(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(14)

        head = QHBoxLayout()
        tl = QVBoxLayout()
        tl.setSpacing(0)
        t = QLabel(APP_NAME)
        t.setObjectName("title")
        s = QLabel("Turn long streams into vertical Shorts")
        s.setObjectName("muted")
        tl.addWidget(t)
        tl.addWidget(s)
        head.addLayout(tl)
        head.addStretch()
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("ghost")
        self.theme_btn.clicked.connect(self.toggle_theme)
        head.addWidget(self.theme_btn)
        outer.addLayout(head)

        # source
        src, sl = card("Source")
        row = QHBoxLayout()
        self.src_edit = QLineEdit()
        self.src_edit.setPlaceholderText("Paste a YouTube link (VOD / past stream) or choose a video file…")
        self.src_edit.returnPressed.connect(self.start_analyze)
        browse = QPushButton("Browse")
        browse.clicked.connect(self.browse_video)
        self.analyze_btn = QPushButton("Find best clips")
        self.analyze_btn.setObjectName("primary")
        self.analyze_btn.clicked.connect(self.start_analyze)
        row.addWidget(self.src_edit, 1)
        row.addWidget(browse)
        row.addWidget(self.analyze_btn)
        sl.addLayout(row)
        outer.addWidget(src)

        body = QHBoxLayout()
        body.setSpacing(14)
        outer.addLayout(body, 1)

        # preview
        pv, pl = card("Preview")
        self.preview = QLabel("Select a clip to preview\nthe vertical layout")
        self.preview.setObjectName("preview")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedSize(288, 512)
        pl.addWidget(self.preview, 0, Qt.AlignHCenter)
        self.cam_info = QLabel("")
        self.cam_info.setObjectName("hint")
        self.cam_info.setWordWrap(True)
        pl.addWidget(self.cam_info)
        pl.addStretch()
        pv.setFixedWidth(330)
        body.addWidget(pv)

        # right column
        right = QVBoxLayout()
        right.setSpacing(14)
        body.addLayout(right, 1)

        st, stl = card("Settings")
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)
        self.model = QComboBox()
        self.model.addItems(MODELS)
        self.model.setCurrentText(self.settings.value("analysis", FAST))
        self.model.setToolTip("Fast finds loud, high-energy moments from the audio in about a minute. Smart reads the speech too (needed for subtitles) but is much slower on a CPU.")
        self.min_len = QSpinBox(minimum=10, maximum=120, value=20, suffix=" s")
        self.max_len = QSpinBox(minimum=15, maximum=180, value=55, suffix=" s")
        self.count = QSpinBox(minimum=3, maximum=40, value=12)
        self.layout_box = QComboBox()
        self.layout_box.addItems(LAYOUTS)
        self.cam_box = QComboBox()
        self.cam_box.addItems(fc.PRESETS)
        self.cam_size = QSlider(Qt.Horizontal, minimum=12, maximum=45, value=24)
        self.cam_size.setToolTip("Facecam size (only for manual corner presets)")
        self.subs = Switch("Subtitles")
        self.subs.setChecked(self.settings.value("subs", False, type=bool))
        self.both = Switch("Also export a no-subtitle copy")
        self.out_edit = QLineEdit(self.settings.value("out", default_out()))
        out_btn = QPushButton("Browse")
        out_btn.clicked.connect(self.browse_out)

        def lab(t):
            l = QLabel(t)
            l.setObjectName("muted")
            return l

        g.addWidget(lab("Analysis"), 0, 0)
        g.addWidget(self.model, 0, 1)
        g.addWidget(lab("Clip length"), 0, 2)
        lr = QHBoxLayout()
        lr.addWidget(self.min_len)
        lr.addWidget(QLabel("to"))
        lr.addWidget(self.max_len)
        g.addLayout(lr, 0, 3)
        g.addWidget(lab("Max clips"), 0, 4)
        g.addWidget(self.count, 0, 5)

        g.addWidget(lab("Layout"), 1, 0)
        g.addWidget(self.layout_box, 1, 1)
        g.addWidget(lab("Facecam"), 1, 2)
        g.addWidget(self.cam_box, 1, 3)
        g.addWidget(lab("Cam size"), 1, 4)
        g.addWidget(self.cam_size, 1, 5)

        g.addWidget(self.subs, 2, 0, 1, 2)
        g.addWidget(self.both, 2, 2, 1, 4)
        g.addWidget(lab("Save to"), 3, 0)
        orow = QHBoxLayout()
        orow.addWidget(self.out_edit, 1)
        orow.addWidget(out_btn)
        g.addLayout(orow, 3, 1, 1, 5)
        g.setColumnStretch(1, 1)
        g.setColumnStretch(3, 1)
        stl.addLayout(g)
        right.addWidget(st)

        cl, cll = card("Suggested clips")
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["", "Score", "Start", "End", "Len", "What's said"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(5, QHeaderView.Stretch)
        for c, w in ((0, 34), (1, 56), (2, 70), (3, 70), (4, 56)):
            hh.setSectionResizeMode(c, QHeaderView.Fixed)
            self.table.setColumnWidth(c, w)
        self.table.itemSelectionChanged.connect(self.schedule_preview)
        self.table.itemChanged.connect(self.on_item_changed)
        cll.addWidget(self.table, 1)
        tip = QLabel("Tip: double-click Start or End to trim (e.g. 12:34.5). Untick clips you don't want.")
        tip.setObjectName("hint")
        cll.addWidget(tip)
        right.addWidget(cl, 1)

        # footer
        foot = QHBoxLayout()
        pcol = QVBoxLayout()
        pcol.setSpacing(4)
        self.status = QLabel("Ready")
        self.status.setObjectName("muted")
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        pcol.addWidget(self.status)
        pcol.addWidget(self.bar)
        foot.addLayout(pcol, 1)
        self.open_btn = QPushButton("Open folder")
        self.open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.out_edit.text())))
        self.export_btn = QPushButton("Export selected")
        self.export_btn.setObjectName("primary")
        self.export_btn.setEnabled(False)
        self.export_btn.clicked.connect(self.start_export)
        foot.addWidget(self.open_btn)
        foot.addWidget(self.export_btn)
        outer.addLayout(foot)

        for w in (self.layout_box, self.cam_box):
            w.currentIndexChanged.connect(self.schedule_preview)
        self.cam_size.valueChanged.connect(self.schedule_preview)
        self.subs.toggled.connect(self.schedule_preview)
        self.subs.toggled.connect(lambda v: self.both.setEnabled(v))
        self.both.setEnabled(self.subs.isChecked())

    # ---------- theme ----------
    def apply_theme(self):
        c = theme.DARK if self.dark else theme.LIGHT
        app = QApplication.instance()
        app.setStyleSheet(theme.qss(c))
        pal = app.palette()
        for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
            pal.setColor(role, QColor(c["text"]))
        app.setPalette(pal)
        self.subs.accent = self.both.accent = QColor(c["accent"])
        self.subs.track = self.both.track = QColor(c["track"])
        self.subs.update()
        self.both.update()
        self.theme_btn.setText("☀  Light" if self.dark else "🌙  Dark")
        self.settings.setValue("dark", self.dark)

    def toggle_theme(self):
        self.dark = not self.dark
        self.apply_theme()

    # ---------- helpers ----------
    def set_busy(self, busy):
        for w in (self.analyze_btn, self.export_btn):
            w.setEnabled(not busy and (w is self.analyze_btn or bool(self.clips)))
        self.src_edit.setEnabled(not busy)

    def on_progress(self, f, msg):
        self.bar.setValue(int(f * 1000))
        if msg:
            self.status.setText(msg)

    def fail(self, msg):
        self.set_busy(False)
        self.bar.setValue(0)
        self.status.setText("Something went wrong")
        QMessageBox.critical(self, APP_NAME, msg[:1500])

    def browse_video(self):
        p, _ = QFileDialog.getOpenFileName(self, "Choose a video", "", "Video (*.mp4 *.mkv *.mov *.webm *.avi *.flv *.ts)")
        if p:
            self.src_edit.setText(p)

    def browse_out(self):
        p = QFileDialog.getExistingDirectory(self, "Save clips to", self.out_edit.text())
        if p:
            self.out_edit.setText(p)

    # ---------- analyze ----------
    def start_analyze(self):
        src = self.src_edit.text().strip()
        if not src or (self.worker and self.worker.isRunning()):
            return
        self.settings.setValue("analysis", self.model.currentText())
        choice = self.model.currentText()
        model = None if choice == FAST else choice.split(": ", 1)[1]
        mn, mx, n = self.min_len.value(), max(self.max_len.value(), self.min_len.value() + 5), self.count.value()
        self.set_busy(True)
        self.table.setRowCount(0)
        self.clips = []
        self.state = None
        self.bar.setValue(0)
        self.status.setText("Starting…")
        self.worker = Worker(lambda prog: pipeline.analyze(src, model, mn, mx, n, work_dir(), prog))
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.analysis_done)
        self.worker.failed.connect(self.fail)
        self.worker.start()

    def analysis_done(self, res):
        self.state = res
        self.frame_cache = {}
        self.clips = res["clips"]
        self.fill_table()
        cam = res["cam"]
        if cam:
            self.cam_info.setText(f"Facecam detected ({cam[2]}×{cam[3]} px). Change it under Facecam if it looks off.")
        else:
            self.cam_info.setText("No facecam auto-detected. Pick a corner under Facecam, or use 'Full frame fit'.")
            if self.cam_box.currentText() == "Auto-detect":
                self.layout_box.setCurrentIndex(2)
        has_words = bool(res["words"])
        self.subs.setEnabled(has_words)
        self.both.setEnabled(has_words and self.subs.isChecked())
        if not has_words:
            self.subs.setChecked(False)
            self.subs.setToolTip("Subtitles need a 'Smart' analysis. Choose one under Analysis and run again.")
            self.status.setText(f"Found {len(self.clips)} clips · fast audio-only analysis (no subtitles)")
        else:
            self.subs.setToolTip("")
            self.status.setText(f"Found {len(self.clips)} clips · speech read on {res['device']} · language: {res['language']}")
        self.bar.setValue(1000)
        self.set_busy(False)
        if self.clips:
            self.table.selectRow(0)

    def fill_table(self):
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.clips))
        for r, c in enumerate(self.clips):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            chk.setCheckState(Qt.Checked if r < 5 else Qt.Unchecked)
            self.table.setItem(r, 0, chk)
            vals = [f"{c['score']:.0f}", fmt_t(c["start"]), fmt_t(c["end"]), f"{c['end'] - c['start']:.0f}s", c["text"]]
            for k, v in enumerate(vals, 1):
                it = QTableWidgetItem(v)
                editable = k in (2, 3)
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | (Qt.ItemIsEditable if editable else Qt.NoItemFlags))
                if k == 5:
                    it.setToolTip(c["text"])
                self.table.setItem(r, k, it)
            self.table.setRowHeight(r, 38)
        self.table.blockSignals(False)

    def on_item_changed(self, it):
        r, col = it.row(), it.column()
        if col not in (2, 3) or r >= len(self.clips):
            return
        v = parse_t(it.text())
        c = self.clips[r]
        dur = self.state["info"]["duration"] if self.state else 1e9
        key = "start" if col == 2 else "end"
        other = c["end"] if col == 2 else c["start"]
        ok = v is not None and 0 <= v <= dur and ((v < other - 3) if col == 2 else (v > other + 3))
        if ok:
            c[key] = v
        self.table.blockSignals(True)
        it.setText(fmt_t(c[key]))
        self.table.item(r, 4).setText(f"{c['end'] - c['start']:.0f}s")
        self.table.blockSignals(False)
        self.schedule_preview()

    # ---------- preview ----------
    def current_cam(self):
        if not self.state:
            return None
        i = self.state["info"]
        return fc.preset_rect(self.cam_box.currentText(), self.state["cam"], i["width"], i["height"], self.cam_size.value())

    def schedule_preview(self, *_):
        self.preview_timer.start()

    def refresh_preview(self):
        if not self.state:
            return
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return
        if self.preview_worker and self.preview_worker.isRunning():
            self.preview_dirty = True
            return
        c = self.clips[rows[0].row()]
        st, i = self.state, self.state["info"]
        src = st["source"]
        cam, layout, subs = self.current_cam(), self.layout_box.currentText(), self.subs.isChecked()
        still = min(1.5, (c["end"] - c["start"]) / 3)
        t = c["start"] + still
        out = os.path.join(self.preview_dir, f"p_{os.getpid()}_{abs(hash((c['start'], c['end'], layout, cam, subs))) & 0xFFFFFF}.png")
        cache = self.frame_cache

        def job(prog):
            key = (id(src), round(t, 1))
            png = cache.get(key)
            if not png or not os.path.isfile(png):  # one frame from the source, cached per moment
                png = os.path.join(self.preview_dir, f"f_{abs(hash(key)) & 0xFFFFFF}.png")
                if not src.frame(t, png):
                    raise RuntimeError("Couldn't read a frame from the video.")
                cache[key] = png
            return render_clip(None, i["width"], i["height"], c["start"], c["end"], out, layout, cam,
                               words=st["words"], subtitles=subs, still_at=still, image=png)

        self.preview_worker = Worker(job)
        self.preview_worker.done.connect(self.show_preview)
        self.preview_worker.failed.connect(lambda m: self.preview.setText("Preview unavailable\n" + m[:120]))
        self.preview_worker.start()

    def show_preview(self, path):
        pm = QPixmap(path)
        if not pm.isNull():
            self.preview.setPixmap(pm.scaled(self.preview.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        if self.preview_dirty:
            self.preview_dirty = False
            QTimer.singleShot(0, self.refresh_preview)

    # ---------- export ----------
    def start_export(self):
        sel = [self.clips[r] for r in range(self.table.rowCount()) if self.table.item(r, 0).checkState() == Qt.Checked]
        if not sel:
            QMessageBox.information(self, APP_NAME, "Tick at least one clip to export.")
            return
        st, out = self.state, self.out_edit.text().strip() or default_out()
        self.settings.setValue("out", out)
        self.settings.setValue("subs", self.subs.isChecked())
        layout, cam, subs, both = self.layout_box.currentText(), self.current_cam(), self.subs.isChecked(), self.both.isChecked()
        self.set_busy(True)
        self.bar.setValue(0)
        self.worker = Worker(lambda prog: pipeline.export(st["source"], sel, st["words"], out, layout, cam, subs, both, prog, work_dir()))
        self.worker.progress.connect(self.on_progress)
        self.worker.done.connect(self.export_done)
        self.worker.failed.connect(self.fail)
        self.worker.start()

    def export_done(self, files):
        self.set_busy(False)
        self.bar.setValue(1000)
        self.status.setText(f"Exported {len(files)} file(s) to {self.out_edit.text()}")
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(files[0])))


def run_app():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    w = MainWindow()
    w.show()
    return app.exec()
