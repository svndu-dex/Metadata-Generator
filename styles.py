STYLESHEET = """
QMainWindow, QDialog {
    background-color: #10151d;
}

QWidget {
    font-family: -apple-system, "Segoe UI", "SF Pro Text", sans-serif;
    font-size: 13px;
    color: #e7edf5;
}

/* Sidebar */
#sidebar {
    background-color: #131a24;
    border-right: 1px solid #263244;
    min-width: 200px;
    max-width: 200px;
}

#logo_label {
    font-size: 13px;
    font-weight: 600;
    color: #f4f7fb;
    padding: 16px 16px 4px 16px;
}

#logo_sub {
    font-size: 11px;
    color: #90a0b5;
    padding: 0 16px 14px 16px;
}

#nav_section_label {
    font-size: 10px;
    color: #6f8298;
    padding: 10px 16px 4px 16px;
    letter-spacing: 0.06em;
    text-transform: uppercase;
}

QPushButton#nav_btn {
    text-align: left;
    padding: 8px 16px;
    border: none;
    border-radius: 0;
    background: transparent;
    color: #9caabd;
    font-size: 13px;
}

QPushButton#nav_btn:hover {
    background-color: #1a2431;
    color: #f4f7fb;
}

QPushButton#nav_btn[active="true"] {
    background-color: #1d2a3a;
    color: #f4f7fb;
    font-weight: 600;
    border-right: 2px solid #58a6ff;
}

/* Main content area */
#content_area {
    background-color: #0f141c;
}

#page_title {
    font-size: 15px;
    font-weight: 600;
    color: #f4f7fb;
}

#page_sub {
    font-size: 12px;
    color: #90a0b5;
}

/* Buttons */
QPushButton#primary_btn {
    background-color: #1f6feb;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 7px 16px;
    font-size: 12px;
    font-weight: 500;
}
QPushButton#primary_btn:hover { background-color: #388bfd; }
QPushButton#primary_btn:pressed { background-color: #1a5fcc; }
QPushButton#primary_btn:disabled { background-color: #223146; color: #7d8ca0; }

QPushButton#secondary_btn {
    background-color: #161f2b;
    color: #e7edf5;
    border: 1px solid #2b384b;
    border-radius: 6px;
    padding: 7px 14px;
    font-size: 12px;
}
QPushButton#secondary_btn:hover { background-color: #1d2836; border-color: #3a4a61; }
QPushButton#secondary_btn:pressed { background-color: #223146; }
QPushButton#secondary_btn:disabled { color: #748397; border-color: #253142; background-color: #121924; }

QPushButton#danger_btn {
    background-color: #221418;
    color: #ffb3b0;
    border: 1px solid #5a2f36;
    border-radius: 6px;
    padding: 7px 14px;
    font-size: 12px;
}
QPushButton#danger_btn:hover { background-color: #2a171d; }

QPushButton#tool_card_btn {
    background-color: #161f2b;
    color: #c7d2df;
    border: 1px solid #2b384b;
    border-radius: 6px;
    padding: 6px;
    font-size: 11px;
}
QPushButton#tool_card_btn:hover { background-color: #1d2836; }

/* Drop zone */
#drop_zone {
    border: 1.5px dashed #3b4c63;
    border-radius: 10px;
    background: #121924;
    padding: 32px;
}
#drop_zone_title { font-size: 16px; font-weight: 600; color: #e7edf5; }
#drop_zone_sub { font-size: 13px; color: #90a0b5; }

/* Cards / Panels */
#card_panel {
    background-color: #161f2b;
    border-radius: 10px;
    border: 1px solid #263244;
}

#meta_label { font-size: 11px; color: #90a0b5; }

QLineEdit, QTextEdit, QPlainTextEdit {
    background-color: #0d1219;
    border: 1px solid #2b384b;
    border-radius: 6px;
    padding: 6px 10px;
    color: #e7edf5;
    font-size: 12px;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus { border-color: #58a6ff; }
QLineEdit[readOnly="true"], QTextEdit[readOnly="true"], QPlainTextEdit[readOnly="true"] {
    background-color: #111823;
    color: #d7e0ea;
}

QComboBox {
    background-color: #0d1219;
    border: 1px solid #2b384b;
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 12px;
    color: #e7edf5;
}
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background-color: #111823;
    color: #e7edf5;
    border: 1px solid #2b384b;
    selection-background-color: #1f6feb;
    selection-color: #ffffff;
}
QComboBox:focus { border-color: #58a6ff; }

QSpinBox {
    background-color: #0d1219;
    border: 1px solid #2b384b;
    border-radius: 6px;
    padding: 5px 8px;
    color: #e7edf5;
}
QSpinBox:focus { border-color: #58a6ff; }

QCheckBox {
    color: #d7e0ea;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #3b4c63;
    background: #0d1219;
}
QCheckBox::indicator:checked {
    background: #1f6feb;
    border-color: #58a6ff;
}

QGroupBox {
    background: #141c27;
    border: 1px solid #263244;
    border-radius: 10px;
    margin-top: 8px;
    padding: 14px;
    padding-top: 20px;
    color: #f4f7fb;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    color: #f4f7fb;
}

/* Progress bar */
QProgressBar {
    border: none;
    background-color: #1d2836;
    border-radius: 3px;
    height: 5px;
    text-align: center;
    font-size: 0px;
}
QProgressBar::chunk {
    background-color: #58a6ff;
    border-radius: 3px;
}

/* Score bars */
#score_bar_good::chunk { background-color: #639922; }
#score_bar_warn::chunk { background-color: #ba7517; }
#score_bar_bad::chunk  { background-color: #e24b4a; }

/* Table / List */
QTableWidget {
    border: 1px solid #263244;
    border-radius: 8px;
    background-color: #111823;
    alternate-background-color: #0d1219;
    gridline-color: #1c2634;
    font-size: 12px;
}
QTableWidget::item { padding: 6px 10px; }
QTableWidget::item:selected { background-color: #17365d; color: #f4f7fb; }
QHeaderView::section {
    background-color: #161f2b;
    border: none;
    border-bottom: 1px solid #263244;
    padding: 6px 10px;
    font-size: 11px;
    color: #90a0b5;
    font-weight: 500;
}

QListWidget {
    border: 1px solid #263244;
    border-radius: 8px;
    background-color: #111823;
    font-size: 12px;
}
QListWidget::item { padding: 6px 10px; }
QListWidget::item:selected { background-color: #17365d; color: #f4f7fb; }

/* Scrollbar */
QScrollBar:vertical {
    background: transparent; width: 8px; margin: 0;
}
QScrollBar::handle:vertical {
    background: #314054; border-radius: 4px; min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }

/* Status bar */
QStatusBar {
    background-color: #131a24;
    color: #90a0b5;
    font-size: 11px;
    border-top: 1px solid #263244;
}

/* Verdict labels */
#verdict_pass {
    background-color: #152218;
    color: #9ddb87;
    border-radius: 6px;
    padding: 10px 14px;
    font-size: 12px;
    font-weight: 500;
    border: 1px solid #274a2f;
}
#verdict_fail {
    background-color: #29171b;
    color: #ffb3b0;
    border-radius: 6px;
    padding: 10px 14px;
    font-size: 12px;
    font-weight: 500;
    border: 1px solid #5a2f36;
}
#verdict_warn {
    background-color: #2b2112;
    color: #ffd38a;
    border-radius: 6px;
    padding: 10px 14px;
    font-size: 12px;
    font-weight: 500;
    border: 1px solid #594524;
}

/* Tag pills */
#tag_pill {
    background-color: #17365d;
    color: #d9ebff;
    border-radius: 12px;
    padding: 3px 10px;
    font-size: 11px;
}

/* Splitter */
QSplitter::handle { background-color: #263244; }
QSplitter::handle:horizontal { width: 1px; }

/* Separator */
#separator { background-color: #263244; max-height: 1px; min-height: 1px; }

/* Api status dot */
#dot_green { color: #9ddb87; font-size: 10px; }
#dot_orange { color: #ffd38a; font-size: 10px; }
#dot_red { color: #ffb3b0; font-size: 10px; }
"""
