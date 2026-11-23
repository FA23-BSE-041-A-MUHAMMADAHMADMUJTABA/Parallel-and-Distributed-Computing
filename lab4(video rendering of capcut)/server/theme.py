"""
Shared UI theme (identical file in client/ and server/).

Design tokens come from the Figma file "CSC-334 Remote Render - Client & Server UI"
(variable collection "Theme / Light"): soft light surfaces, one muted indigo accent,
muted green / amber / red for status. No dark mode, no neon colors.

theme.install() must be called BEFORE the first window is created. It
  1. switches CustomTkinter to the light palette (defaults for every widget),
  2. wraps widget constructors / configure() so every colour that the older code
     passes in (old dark-slate hex values) is translated to the new palette,
  3. normalises corner radii and the font family.
"""
import colorsys
import sys

import customtkinter as ctk

# ---- tokens (read back from Figma variables) -------------------------------
P = {
    "bg_app": "#F4F5F7", "surface": "#FFFFFF", "subtle": "#F8F9FB", "input": "#FFFFFF", "console": "#F1F3F7",
    "border": "#E4E7EC",
    "text": "#1F2937", "text2": "#5B6577", "muted": "#8A93A5", "on_accent": "#FFFFFF",
    "accent": "#4A63C8", "accent_hover": "#3D54B0", "accent_soft": "#E8ECFA", "accent_soft_hover": "#DAE0F4",
    "success": "#3F8F6B", "success_soft": "#E4F2EA",
    "warning": "#B7791F", "warning_soft": "#FBF1DC", "warning_soft_hover": "#F5E3BC",
    "danger": "#C0504D", "danger_soft": "#F8E5E4", "danger_soft_hover": "#F1D4D2",
    "secondary_hover": "#F1F3F7",
}
R_SM, R_MD, R_LG = 8, 12, 16
FONT_FAMILY = "Segoe UI" if sys.platform == "win32" else None   # Inter in Figma; Segoe UI is its closest system font
_PALETTE = {v.lower() for v in P.values()}

ROLE_COLOR = {"accent": P["accent"], "success": P["success"], "warning": P["warning"], "danger": P["danger"]}
ROLE_SOFT = {"accent": P["accent_soft"], "success": P["success_soft"], "warning": P["warning_soft"], "danger": P["danger_soft"]}
ROLE_SOFT_HOVER = {"accent": P["accent_soft_hover"], "success": "#D5EBDF", "warning": P["warning_soft_hover"],
                   "danger": P["danger_soft_hover"]}


# ---- colour helpers --------------------------------------------------------
def _pick(value):
    """First/last concrete colour string of a CTk colour (str or (light, dark))."""
    if isinstance(value, (tuple, list)):
        value = value[-1]
    return value if isinstance(value, str) else None


def _hls(hexstr):
    h = hexstr.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except ValueError:
        return None
    hh, ll, ss = colorsys.rgb_to_hls(r, g, b)
    return hh * 360.0, ll, ss


def _role(hexstr):
    """neutral | accent | success | warning | danger  (by hue)."""
    c = _hls(hexstr)
    if c is None:
        return "neutral"
    deg, l, s = c
    if s < 0.22:
        return "neutral"
    if deg < 22 or deg >= 335:
        return "danger"
    if deg < 70:
        return "warning"
    if deg < 170:
        return "success"
    return "accent"


def _is_ours(value):
    s = _pick(value)
    return bool(s) and (s.lower() in _PALETTE or s.lower() == "transparent")


def _text_color(value):
    s = _pick(value)
    if not s or _is_ours(value):
        return value
    c = _hls(s)
    if c is None:
        return value
    _, l, sat = c
    role = _role(s)
    if role == "accent" and l > 0.62:      # old light-blue headings -> dark heading text (Figma card titles)
        return P["text"]
    if role != "neutral":
        return ROLE_COLOR[role]
    if l > 0.80 or l < 0.30:
        return P["text"]
    return P["text2"]


def _is_dark(value):
    s = _pick(value)
    c = _hls(s) if s else None
    return c is not None and c[1] < 0.55


# ---- per-widget kwarg translators -----------------------------------------
def _map_frame(w, k, init):
    if "fg_color" in k and not _is_ours(k["fg_color"]):
        if _is_dark(k["fg_color"]):
            k["fg_color"] = P["subtle"]
            if "border_width" not in k:
                k["border_width"] = 1
            k.setdefault("border_color", P["border"])
    if k.get("corner_radius", 0) and k["corner_radius"] > 0:
        k["corner_radius"] = R_MD
    if "border_color" in k and not _is_ours(k["border_color"]):
        k["border_color"] = P["border"]


def _map_label(w, k, init):
    txt_in = k.get("text_color")
    if "text_color" in k:
        k["text_color"] = _text_color(k["text_color"])
        # status pill: when only the text colour changes at runtime, recolour the soft background too
        if not init and "fg_color" not in k:
            cur = _pick(getattr(w, "_fg_color", None))
            if cur and cur.lower() in {v.lower() for v in ROLE_SOFT.values()}:
                for role, col in ROLE_COLOR.items():
                    if _pick(k["text_color"]) == col:
                        k["fg_color"] = ROLE_SOFT[role]
    if "fg_color" in k and not _is_ours(k["fg_color"]):
        base = _pick(txt_in) if txt_in else None
        role = _role(base) if base else "neutral"
        k["fg_color"] = ROLE_SOFT.get(role, P["console"])
        k["corner_radius"] = R_MD
    elif "fg_color" in k and _pick(k["fg_color"]) and _pick(k["fg_color"]).lower() != "transparent" and "text_color" in k:
        # configure(): soft badge follows the (already mapped) text colour
        for role, col in ROLE_COLOR.items():
            if _pick(k["text_color"]) == col and _pick(k["fg_color"]).lower() in {v.lower() for v in ROLE_SOFT.values()}:
                k["fg_color"] = ROLE_SOFT[role]


def _map_button(w, k, init):
    fg = k.get("fg_color")
    if fg is not None and not _is_ours(fg):
        role = _role(_pick(fg) or "")
        if role == "neutral":
            k.update(fg_color=P["surface"], hover_color=P["secondary_hover"], text_color=P["text"],
                     border_width=1, border_color=P["border"])
        elif role == "success":          # primary action
            k.update(fg_color=P["accent"], hover_color=P["accent_hover"], text_color=P["on_accent"], border_width=0)
        elif role == "accent":           # secondary coloured action
            k.update(fg_color=P["accent_soft"], hover_color=P["accent_soft_hover"], text_color=P["accent"], border_width=0)
        else:                            # warning / danger -> soft
            k.update(fg_color=ROLE_SOFT[role], hover_color=ROLE_SOFT_HOVER[role], text_color=ROLE_COLOR[role], border_width=0)
    else:
        if "hover_color" in k and not _is_ours(k["hover_color"]):
            k["hover_color"] = P["accent_hover"]
        if "text_color" in k:
            k["text_color"] = _text_color(k["text_color"]) if not _is_ours(k["text_color"]) else k["text_color"]
        if init and "fg_color" not in k:        # plain buttons (Browse, Refresh...) -> secondary style
            k.update(fg_color=P["surface"], hover_color=P["secondary_hover"], text_color=P["text"],
                     border_width=1, border_color=P["border"])
    if "border_color" in k and not _is_ours(k["border_color"]):
        k["border_color"] = P["border"]
    k["text_color_disabled"] = P["muted"]
    if k.get("corner_radius", 1) != 0:
        k["corner_radius"] = R_SM


def _map_entry(w, k, init):
    if init or "fg_color" in k:
        k["fg_color"] = P["input"]
    k.setdefault("border_color", P["border"]) if init else None
    if "border_color" in k:
        k["border_color"] = P["border"]
    if init:
        k["border_width"] = 1
        k["text_color"] = P["text"]
        k["placeholder_text_color"] = P["muted"]
        k["corner_radius"] = R_SM
    elif "text_color" in k:
        k["text_color"] = _text_color(k["text_color"])


def _map_textbox(w, k, init):
    if init or "fg_color" in k:
        k["fg_color"] = P["console"]
    if "text_color" in k:
        k["text_color"] = P["text2"]
    elif init:
        k["text_color"] = P["text2"]
    if init:
        k["border_width"] = 1
        k["border_color"] = P["border"]
        k["corner_radius"] = R_SM


def _map_combo(w, k, init):
    if init:
        k.update(fg_color=P["input"], border_color=P["border"], border_width=1, button_color=P["accent_soft"],
                 button_hover_color=P["accent_soft_hover"], text_color=P["text"], dropdown_fg_color=P["surface"],
                 dropdown_hover_color=P["accent_soft"], dropdown_text_color=P["text"], corner_radius=R_SM)


def _map_progress(w, k, init):
    if init:
        k.update(fg_color=P["console"], progress_color=P["accent"])
        k["border_width"] = 0


def _map_check(w, k, init):
    if init:
        k.update(fg_color=P["accent"], hover_color=P["accent_hover"], border_color=P["border"],
                 text_color=P["text"], checkmark_color=P["on_accent"], corner_radius=6)


def _map_tabview(w, k, init):
    if init:
        k.update(fg_color="transparent", border_width=0, corner_radius=R_MD,
                 segmented_button_fg_color=P["console"], segmented_button_selected_color=P["surface"],
                 segmented_button_selected_hover_color=P["surface"],
                 segmented_button_unselected_color=P["console"], segmented_button_unselected_hover_color=P["border"],
                 text_color=P["text"])


def _map_scrollable(w, k, init):
    if init:
        if "fg_color" in k and not _is_ours(k["fg_color"]) and _is_dark(k["fg_color"]):
            k["fg_color"] = P["surface"]
        k.setdefault("fg_color", P["surface"])
        k["corner_radius"] = R_MD
        k["border_width"] = 1
        k["border_color"] = P["border"]
        k["label_text_color"] = P["text2"]
        k["scrollbar_button_color"] = "#D5DAE3"
        k["scrollbar_button_hover_color"] = "#BCC3D0"


_PATCHED = False


def _wrap(cls, mapper):
    orig_init, orig_conf = cls.__init__, cls.configure

    def __init__(self, *a, **k):
        mapper(self, k, True)
        orig_init(self, *a, **k)

    def configure(self, *a, **k):
        mapper(self, k, False)
        return orig_conf(self, *a, **k)

    cls.__init__ = __init__
    cls.configure = configure


def install():
    """Apply the light theme. Call once, before creating the main window."""
    global _PATCHED
    ctk.set_appearance_mode("Light")
    ctk.set_default_color_theme("blue")
    if _PATCHED:
        return
    _PATCHED = True

    th = ctk.ThemeManager.theme

    def upd(name, **vals):
        if name in th:
            for key, val in vals.items():
                th[name][key] = val

    upd("CTk", fg_color=P["bg_app"])
    upd("CTkToplevel", fg_color=P["bg_app"])
    upd("CTkFrame", fg_color=P["surface"], top_fg_color=P["subtle"], border_color=P["border"])
    upd("CTkLabel", text_color=P["text"])
    upd("CTkScrollbar", button_color="#D5DAE3", button_hover_color="#BCC3D0")
    if FONT_FAMILY:
        upd("CTkFont", family=FONT_FAMILY)

    for cls, mapper in (
        (ctk.CTkFrame, _map_frame), (ctk.CTkLabel, _map_label), (ctk.CTkButton, _map_button),
        (ctk.CTkEntry, _map_entry), (ctk.CTkTextbox, _map_textbox), (ctk.CTkComboBox, _map_combo),
        (ctk.CTkProgressBar, _map_progress), (ctk.CTkCheckBox, _map_check), (ctk.CTkTabview, _map_tabview),
        (ctk.CTkScrollableFrame, _map_scrollable),
    ):
        _wrap(cls, mapper)

    if FONT_FAMILY:
        orig_font_init = ctk.CTkFont.__init__

        def font_init(self, *a, **k):
            if k.get("family") in ("Inter", None) and "family" in k:
                k["family"] = FONT_FAMILY
            orig_font_init(self, *a, **k)
        ctk.CTkFont.__init__ = font_init
