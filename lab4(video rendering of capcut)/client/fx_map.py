"""
Shared (identical in client/ and server/): maps CapCut effect / filter / animation / transition NAMES
to FFmpeg equivalents.  CapCut's real effect packs are proprietary cloud assets, so these are close
APPROXIMATIONS chosen by keyword; anything that cannot be mapped returns None and is reported.
"""
from typing import Optional, Dict, Any, List


def _has(name: str, *words: str) -> bool:
    n = name.lower()
    return any(w in n for w in words)


# ---------------------------------------------------------------------------
# Filters / video effects / adjustments  ->  an FFmpeg filter string (yuv420p safe)
# ---------------------------------------------------------------------------
def map_effect(name: str, params: Optional[Dict[str, float]] = None) -> Optional[str]:
    n = (name or "").lower()
    p = params or {}
    if not n:
        return None
    # --- adjustments (values -1..1 in CapCut)
    if n in ("brightness", "contrast", "saturation", "sharpen", "temperature", "tint", "fade",
             "highlight", "shadow", "vignette", "grain", "hue", "exposure", "highlights", "shadows"):
        v = float(p.get("value", 0.0))
        if n in ("brightness", "exposure"):
            return f"eq=brightness={max(-1, min(1, v)) * 0.3:.3f}"
        if n == "contrast":
            return f"eq=contrast={1 + max(-1, min(1, v)) * 0.6:.3f}"
        if n == "saturation":
            return f"eq=saturation={max(0.0, 1 + max(-1, min(1, v))):.3f}"
        if n == "sharpen":
            return f"unsharp=5:5:{max(0.0, v) * 1.5:.2f}"
        if n == "temperature":
            return f"colorbalance=rs={v * 0.2:.3f}:bs={-v * 0.2:.3f}"
        if n == "tint":
            return f"colorbalance=gs={-v * 0.15:.3f}"
        if n in ("highlight", "highlights"):
            return f"eq=gamma={1 - v * 0.2:.3f}"
        if n in ("shadow", "shadows"):
            return f"eq=gamma={1 - v * 0.25:.3f}"
        if n == "vignette":
            return "vignette=PI/4" if v > 0 else None
        if n == "grain":
            return f"noise=alls={int(abs(v) * 25)}:allf=t" if v else None
        if n == "fade":
            return f"eq=contrast={1 - abs(v) * 0.3:.3f}:brightness={abs(v) * 0.08:.3f}"
        if n == "hue":
            return f"hue=h={v * 60:.1f}"
        return None
    # --- looks / filters
    if _has(n, "black", "b&w", "b & w", "mono", "grey", "gray", "noir", "bw", "monochrome"):
        return "hue=s=0"
    if _has(n, "sepia", "vintage", "retro", "old", "nostalg", "1980", "1990", "film"):
        if _has(n, "grain") and not _has(n, "vintage", "retro", "old"):
            return "noise=alls=18:allf=t"
        return "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131"
    if _has(n, "warm", "sunset", "golden", "summer", "sunny"):
        return "colorbalance=rs=.14:gs=.03:bs=-.14,eq=saturation=1.1"
    if _has(n, "cool", "cold", "winter", "ice", "blue"):
        return "colorbalance=rs=-.12:bs=.14,eq=saturation=1.05"
    if _has(n, "cinema", "movie", "teal", "orange", "blockbuster", "drama"):
        return "eq=contrast=1.12:saturation=0.92,colorbalance=rs=.07:bs=.07:rm=.04:bm=-.04"
    if _has(n, "vivid", "vibrant", "bright", "clear", "fresh", "hdr", "pop", "color boost", "rich"):
        return "eq=saturation=1.35:contrast=1.08:brightness=0.02"
    if _has(n, "dark", "moody", "night", "dim"):
        return "eq=brightness=-0.08:contrast=1.12:saturation=0.9"
    if _has(n, "soft", "dream", "glow", "bloom", "haze", "mist"):
        return "gblur=sigma=2.2,eq=brightness=0.03:saturation=1.1"
    if _has(n, "negative", "invert"):
        return "negate"
    if _has(n, "blur", "defocus", "lens blur", "gaussian"):
        return "gblur=sigma=8"
    if _has(n, "vignette", "dark corner", "corner"):
        return "vignette=PI/4"
    if _has(n, "grain", "noise", "static", "tv", "snow"):
        return "noise=alls=22:allf=t"
    if _has(n, "glitch", "rgb", "chromatic", "split", "distort", "aberration", "vhs", "analog"):
        return "chromashift=cbh=8:crh=-8,noise=alls=8:allf=t"
    if _has(n, "sharp", "clarity", "detail"):
        return "unsharp=5:5:1.2"
    if _has(n, "flash", "light leak", "lightleak"):
        return "eq=brightness=0.18:saturation=1.2"
    if _has(n, "bw", "gray"):
        return "hue=s=0"
    return None


# ---------------------------------------------------------------------------
# Segment animations (in / out / loop)
# ---------------------------------------------------------------------------
def map_animation(name: str, typ: str) -> Optional[Dict[str, Any]]:
    """Returns {"kind": fade|zoom_in|zoom_out|slide|spin|pulse|swing|none, "dir": left|right|up|down}"""
    n = (name or "").lower()
    if not n:
        return None
    typ = (typ or "in").lower()
    if typ in ("loop", "group", "combo"):
        if _has(n, "heart", "pulse", "beat", "throb", "zoom", "breath", "jump", "bounce"):
            return {"kind": "pulse"}
        if _has(n, "swing", "shake", "wobble", "pendulum", "tilt", "rock", "wave", "flutter"):
            return {"kind": "swing"}
        if _has(n, "spin", "rotat", "swirl", "turn"):
            return {"kind": "spin_loop"}
        return None
    d = None
    if _has(n, "left"):
        d = "left"
    elif _has(n, "right"):
        d = "right"
    elif _has(n, "up", "top"):
        d = "up"
    elif _has(n, "down", "bottom"):
        d = "down"
    if _has(n, "slide", "push", "move", "roll", "fly", "swipe", "wipe", "shift"):
        return {"kind": "slide", "dir": d or "left"}
    if _has(n, "zoom out", "shrink", "scale down", "contract"):
        return {"kind": "zoom_out"}
    if _has(n, "zoom", "expan", "pop", "scale", "grow", "enlarge", "bounce", "rise"):
        return {"kind": "zoom_in"}
    if _has(n, "spin", "rotat", "swirl", "turn", "flip", "twirl", "whirl"):
        return {"kind": "spin"}
    if _has(n, "fade", "dissolve", "blur", "appear", "flash", "glow", "mist", "blink", "typewriter", "type"):
        return {"kind": "fade"}
    return {"kind": "fade"}   # unknown entrance/exit style -> soft fade (closest neutral)


# ---------------------------------------------------------------------------
# Transitions between clips
# ---------------------------------------------------------------------------
def map_transition(name: str) -> Dict[str, Any]:
    """Always returns something (unknown names become a dissolve) + 'exact' flag."""
    n = (name or "").lower()
    d = None
    if _has(n, "left"):
        d = "left"
    elif _has(n, "right"):
        d = "right"
    elif _has(n, "up", "top"):
        d = "up"
    elif _has(n, "down", "bottom"):
        d = "down"
    if _has(n, "slide", "push", "wipe", "swipe", "roll", "pull", "cover", "reveal", "shutter", "page", "door"):
        return {"kind": "slide", "dir": d or "left", "exact": _has(n, "slide", "push")}
    if _has(n, "zoom", "scale", "expand", "pop"):
        return {"kind": "zoom", "exact": True}
    if _has(n, "spin", "rotat", "swirl", "twirl"):
        return {"kind": "spin", "exact": True}
    if _has(n, "dissolve", "fade", "mix", "cross", "blend", "superimpose", "overlay"):
        return {"kind": "dissolve", "exact": True}
    if _has(n, "black", "dip"):
        return {"kind": "dip", "exact": True}
    return {"kind": "dissolve", "exact": False}
