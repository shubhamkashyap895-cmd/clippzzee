"""Dark and light themes (Qt style sheets)."""

DARK = dict(
    bg="#0e1014", panel="#161a21", panel2="#1c212a", border="#262c38", text="#e7e9ef",
    muted="#8a93a6", accent="#7c5cff", accent_hi="#9079ff", accent_text="#ffffff",
    input="#11141a", sel="#2a2f3d", track="#3a4150",
)
LIGHT = dict(
    bg="#f4f5f8", panel="#ffffff", panel2="#f0f1f5", border="#dfe2ea", text="#161922",
    muted="#6a7285", accent="#6b4bf0", accent_hi="#5a3ae0", accent_text="#ffffff",
    input="#ffffff", sel="#e7e3ff", track="#c3c8d4",
)


def qss(c: dict) -> str:
    return f"""
* {{ font-family: "Segoe UI", "Inter", sans-serif; font-size: 13px; color: {c['text']}; }}
QMainWindow, QWidget#root {{ background: {c['bg']}; }}
QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 22px; font-weight: 700; }}
QLabel#muted, QLabel#hint {{ color: {c['muted']}; }}
QLabel#cardTitle {{ font-size: 12px; font-weight: 600; color: {c['muted']}; letter-spacing: 1px; }}
QFrame#card {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 14px; }}
QLabel#preview {{ background: {c['input']}; border: 1px solid {c['border']}; border-radius: 12px; color: {c['muted']}; }}

QLineEdit, QComboBox, QSpinBox {{
    background: {c['input']}; border: 1px solid {c['border']}; border-radius: 9px;
    padding: 7px 10px; selection-background-color: {c['accent']}; selection-color: white;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border: 1px solid {c['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {c['panel']}; border: 1px solid {c['border']}; selection-background-color: {c['sel']};
    outline: 0; padding: 4px;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

QPushButton {{
    background: {c['panel2']}; border: 1px solid {c['border']}; border-radius: 9px; padding: 8px 16px; font-weight: 600;
}}
QPushButton:hover {{ border-color: {c['accent']}; }}
QPushButton:disabled {{ color: {c['muted']}; }}
QPushButton#primary {{ background: {c['accent']}; border: none; color: {c['accent_text']}; }}
QPushButton#primary:hover {{ background: {c['accent_hi']}; }}
QPushButton#primary:disabled {{ background: {c['track']}; color: {c['muted']}; }}
QPushButton#ghost {{ background: transparent; }}

QTableWidget {{
    background: {c['input']}; border: 1px solid {c['border']}; border-radius: 10px;
    gridline-color: transparent; selection-background-color: {c['sel']}; selection-color: {c['text']};
    outline: 0;
}}
QTableWidget::item {{ padding: 6px 8px; border-bottom: 1px solid {c['border']}; }}
QTableWidget::item:selected {{ background: {c['sel']}; }}
QHeaderView::section {{
    background: {c['panel']}; color: {c['muted']}; border: none; border-bottom: 1px solid {c['border']};
    padding: 8px; font-weight: 600;
}}
QTableCornerButton::section {{ background: {c['panel']}; border: none; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {c['track']}; background: {c['input']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; }}

QProgressBar {{ background: {c['panel2']}; border: none; border-radius: 6px; height: 10px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 6px; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['track']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ height: 0; }}
QToolTip {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 6px; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['track']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {c['accent']}; border: 2px solid {c['panel']}; width: 12px; height: 12px; margin: -6px 0; border-radius: 8px; }}
"""
