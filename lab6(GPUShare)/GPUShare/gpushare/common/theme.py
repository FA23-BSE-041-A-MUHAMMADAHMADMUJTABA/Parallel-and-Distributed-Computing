"""Design tokens (exported from the Figma file 'GPUShare - Client & Server UI/UX') and the Qt stylesheet."""
T = dict(
    canvas="#F3F5F8", surface="#FFFFFF", subtle="#EDF0F4", sidebar="#FAFBFC",
    border="#D9DFE7", border_strong="#B4BECB",
    text="#18222F", text2="#4B586A", text3="#6B788A",
    primary="#1F5FA8", primary_hover="#184E8C", primary_subtle="#E7EFF8", primary_border="#BBD0E8",
    success="#1E7A4F", success_bg="#E5F3EC", warning="#9A5B00", warning_bg="#FBF0DC",
    danger="#B3382C", danger_bg="#FBE9E7",
    gpu="#1F5FA8", cpu="#B4691F", teal="#2F7F73", violet="#6A5B9A", grid="#E3E8EE",
)
FONT = '"Segoe UI Variable Text", "Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif'
MONO = '"Cascadia Mono", "Consolas", "Roboto Mono", "Courier New", monospace'


def stylesheet():
    t = T
    return f"""
* {{ font-family: {FONT}; font-size: 14px; color: {t['text']}; outline: none; }}
QMainWindow, QWidget#root, QScrollArea, QScrollArea > QWidget > QWidget {{ background: {t['canvas']}; }}
QWidget#page {{ background: {t['canvas']}; }}
QFrame#sidebar {{ background: {t['sidebar']}; border-right: 1px solid {t['border']}; }}
QFrame#card {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QFrame#panel {{ background: {t['subtle']}; border: none; border-radius: 8px; }}
QFrame#note {{ background: {t['primary_subtle']}; border: 1px solid {t['primary_border']}; border-radius: 12px; }}
QFrame#good {{ background: {t['success_bg']}; border: none; border-radius: 8px; }}
QFrame#divider {{ background: {t['border']}; border: none; max-height: 1px; min-height: 1px; }}
QLabel {{ background: transparent; border: none; }}
QLabel[role="title"] {{ font-size: 24px; font-weight: 600; }}
QLabel[role="sub"] {{ color: {t['text2']}; }}
QLabel[role="heading"] {{ font-size: 15px; font-weight: 600; }}
QLabel[role="brand"] {{ font-size: 18px; font-weight: 600; }}
QLabel[role="caption"] {{ font-size: 12px; color: {t['text2']}; }}
QLabel[role="faint"] {{ font-size: 12px; color: {t['text3']}; }}
QLabel[role="label"] {{ font-size: 12px; font-weight: 500; color: {t['text2']}; }}
QLabel[role="metric"] {{ font-size: 28px; font-weight: 600; }}
QLabel[role="mono"] {{ font-family: {MONO}; font-size: 13px; color: {t['text2']}; }}
QLabel[role="bigmono"] {{ font-family: {MONO}; font-size: 24px; font-weight: 600; }}
QLabel[role="strong"] {{ font-weight: 600; }}
QLabel[role="mark"] {{ background: {t['primary']}; color: white; border-radius: 8px; font-weight: 600; font-size: 15px; }}
QLabel[role="badge"] {{ border-radius: 11px; padding: 2px 10px; font-size: 12px; font-weight: 500; }}
QLabel[kind="success"] {{ background: {t['success_bg']}; color: {t['success']}; }}
QLabel[kind="info"] {{ background: {t['primary_subtle']}; color: {t['primary']}; }}
QLabel[kind="warning"] {{ background: {t['warning_bg']}; color: {t['warning']}; }}
QLabel[kind="neutral"] {{ background: {t['subtle']}; color: {t['text2']}; }}
QLabel[kind="danger"] {{ background: {t['danger_bg']}; color: {t['danger']}; }}
QLabel[kind="good"] {{ color: {t['success']}; font-weight: 600; }}
QPushButton {{ border-radius: 6px; padding: 9px 16px; font-weight: 500; }}
QPushButton[kind="primary"] {{ background: {t['primary']}; color: white; border: none; }}
QPushButton[kind="primary"]:hover {{ background: {t['primary_hover']}; }}
QPushButton[kind="primary"]:disabled {{ background: {t['border_strong']}; }}
QPushButton[kind="secondary"] {{ background: {t['surface']}; border: 1px solid {t['border_strong']}; color: {t['text']}; }}
QPushButton[kind="secondary"]:hover {{ background: {t['subtle']}; }}
QPushButton[kind="secondary"]:disabled {{ color: {t['text3']}; background: {t['subtle']}; border-color: {t['border']}; }}
QPushButton[kind="danger"] {{ background: {t['surface']}; border: 1px solid {t['danger']}; color: {t['danger']}; }}
QPushButton[kind="danger"]:hover {{ background: {t['danger_bg']}; }}
QPushButton[kind="danger"]:disabled {{ color: {t['text3']}; border-color: {t['border']}; }}
QPushButton[nav="true"] {{ background: transparent; border: none; text-align: left; padding: 0 12px; height: 40px; color: {t['text2']}; }}
QPushButton[nav="true"]:hover {{ background: {t['subtle']}; }}
QPushButton[nav="true"]:checked {{ background: {t['primary_subtle']}; color: {t['primary']}; font-weight: 600; }}
QPushButton[seg="true"] {{ background: transparent; border: 1px solid transparent; color: {t['text2']}; padding: 8px 14px; }}
QPushButton[seg="true"]:checked {{ background: {t['surface']}; border: 1px solid {t['border']}; color: {t['text']}; font-weight: 600; }}
QFrame#segwrap {{ background: {t['subtle']}; border-radius: 8px; }}
QFrame#option {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; }}
QFrame#option[selected="true"] {{ background: {t['primary_subtle']}; border: 2px solid {t['primary']}; }}
QFrame#serverrow {{ background: {t['surface']}; border: 1px solid {t['border']}; border-radius: 8px; }}
QFrame#serverrow[selected="true"] {{ background: {t['primary_subtle']}; border: 2px solid {t['primary']}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{ background: {t['surface']}; border: 1px solid {t['border_strong']}; border-radius: 6px; padding: 8px 12px; min-height: 22px; selection-background-color: {t['primary_border']}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border: 2px solid {t['primary']}; padding: 7px 11px; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {t['surface']}; border: 1px solid {t['border']}; selection-background-color: {t['primary_subtle']}; selection-color: {t['text']}; }}
QProgressBar {{ background: {t['subtle']}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {t['primary']}; border-radius: 4px; }}
QPlainTextEdit {{ background: {t['surface']}; border: none; font-family: {MONO}; font-size: 13px; color: {t['text2']}; }}
QTableWidget {{ background: {t['surface']}; border: none; gridline-color: {t['border']}; }}
QHeaderView::section {{ background: {t['surface']}; border: none; border-bottom: 1px solid {t['border']}; padding: 8px; color: {t['text2']}; font-weight: 500; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {t['border_strong']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QToolTip {{ background: {t['text']}; color: white; border: none; padding: 6px 8px; }}
QMessageBox {{ background: {t['surface']}; }}
"""
