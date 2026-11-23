"""
================================================================================
CSC-334: Parallel and Distributed Computing
Lab 4: Custom Distributed Task Offloading & Remote GPU Rendering System
Module: server/timeline_renderer.py
Description: Renders a CapCut timeline "render plan" (sent by Computer A) on
             Computer B with FFmpeg: multi-clip timeline, trims/splits, speed,
             volume, scale/position/rotation/flip/opacity, overlay layers,
             audio mixing and text layers.  NVENC (GPU) with CPU libx264 fallback.

NOT reproduced (reported in the log): CapCut-proprietary effects, animations,
transitions, filters, stickers, masks, keyframes.
================================================================================
"""

import os
import re
import sys
import time
import shutil
import threading
import subprocess
from typing import Dict, Any, List, Optional, Callable, Tuple

# Approximate mapping: CapCut text "size" -> pixels (for a 1080-short-side canvas)
TEXT_PX_PER_SIZE = 4.5

FONT_CANDIDATES = [
    "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/calibri.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]


def _no_window_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def probe_media(ffmpeg: str, path: str) -> Dict[str, Any]:
    """Reads width/height/has_audio/duration of a media file via the ffmpeg banner."""
    info = {"width": 0, "height": 0, "has_audio": False, "has_video": False, "duration": 0.0}
    try:
        res = subprocess.run([ffmpeg, "-hide_banner", "-i", path], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, timeout=20,
                             creationflags=_no_window_flags(), errors="replace")
        err = res.stderr or ""
        m = re.search(r"Video:.*?,\s*(\d{2,5})x(\d{2,5})", err)
        if m:
            info["width"], info["height"], info["has_video"] = int(m.group(1)), int(m.group(2)), True
        elif "Video:" in err:
            info["has_video"] = True
        info["has_audio"] = "Audio:" in err
        d = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", err)
        if d:
            info["duration"] = int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3))
    except Exception:
        pass
    return info


def find_font() -> str:
    for f in FONT_CANDIDATES:
        if os.path.isfile(f):
            return f
    return ""


def _even(v: float) -> int:
    v = int(round(v))
    return max(2, v - (v % 2))


def atempo_chain(speed: float) -> str:
    """atempo only accepts 0.5..2.0 per instance, so chain for other speeds."""
    parts = []
    s = speed
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    parts.append(f"atempo={s:.5f}")
    return ",".join(parts)


def _hex_color(rgb: List[float]) -> str:
    r, g, b = [max(0, min(255, int(round(c * 255)))) for c in rgb[:3]]
    return f"0x{r:02x}{g:02x}{b:02x}"


def render_text_png(path: str, text: str, px: int, rgb: List[float], font_path: str) -> None:
    """Rasterises a CapCut text layer to a transparent PNG (white/colored fill + dark outline)."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        font = ImageFont.truetype(font_path, px) if font_path else ImageFont.load_default(size=px)
    except Exception:
        font = ImageFont.load_default(size=px)
    stroke = max(1, px // 22)
    probe = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    bbox = probe.multiline_textbbox((0, 0), text, font=font, stroke_width=stroke, align="center", spacing=px // 6)
    w = max(2, int(bbox[2] - bbox[0]) + stroke * 4)
    h = max(2, int(bbox[3] - bbox[1]) + stroke * 4)
    img = Image.new("RGBA", (w + (w % 2), h + (h % 2)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = tuple(max(0, min(255, int(round(c * 255)))) for c in (list(rgb) + [1, 1, 1])[:3]) + (255,)
    d.multiline_text((stroke * 2 - bbox[0], stroke * 2 - bbox[1]), text, font=font, fill=col,
                     stroke_width=stroke, stroke_fill=(0, 0, 0, 170), align="center", spacing=px // 6)
    img.save(path, "PNG")


# ----------------------------------------------------------------------------
# Expression helpers (all times are ABSOLUTE output-timeline seconds)
# ----------------------------------------------------------------------------
def _ramp(T: str, ts: float, d: float) -> str:
    d = max(d, 1e-3)
    return f"min(max(({T}-{ts:.4f})/{d:.4f},0),1)"


def _pw(points, T: str, default: str) -> str:
    """Piecewise-linear ffmpeg expression through [(t_abs, value), ...]."""
    if not points:
        return default
    pts = sorted((float(t), float(v)) for t, v in points)
    if len(pts) == 1:
        return f"({pts[0][1]:.5f})"
    expr = f"({pts[-1][1]:.5f})"
    for i in range(len(pts) - 2, -1, -1):
        t0, v0 = pts[i]
        t1, v1 = pts[i + 1]
        dt = max(t1 - t0, 1e-6)
        expr = f"if(lt({T},{t1:.4f}),{v0:.5f}+({v1 - v0:.5f})*({T}-{t0:.4f})/{dt:.4f},{expr})"
    return f"if(lt({T},{pts[0][0]:.4f}),{pts[0][1]:.5f},{expr})"


def _mask_expr(mask: Dict[str, Any]) -> str:
    """geq alpha multiplier (0..1) for a CapCut mask, in clip-local X/Y/W/H terms."""
    shape = mask.get("shape", "circle")
    cx = f"(W/2*(1+({mask.get('cx', 0.0):.4f})))"
    cy = f"(H/2*(1-({mask.get('cy', 0.0):.4f})))"
    rx = f"(W*{max(0.02, mask.get('w', 0.5)):.4f}/2)"
    ry = f"(H*{max(0.02, mask.get('h', 0.5)):.4f}/2)"
    soft = max(0.01, min(1.0, float(mask.get("feather", 0.0)) / 100.0 * 0.5))
    if shape == "circle":
        m = f"clip((1-hypot((X-{cx})/{rx},(Y-{cy})/{ry}))/{soft:.3f},0,1)"
    elif shape == "rect":
        m = (f"min(clip(({rx}-abs(X-{cx}))/({soft:.3f}*{rx}),0,1),"
             f"clip(({ry}-abs(Y-{cy}))/({soft:.3f}*{ry}),0,1))")
    else:  # linear split
        import math
        r = math.radians(float(mask.get("rot", 0.0)))
        m = f"clip(0.5-((X-{cx})*sin({r:.5f})+(Y-{cy})*cos({r:.5f}))/({soft:.3f}*H+1),0,1)"
    if mask.get("invert"):
        m = f"(1-{m})"
    return m


def _dir_sign(direction: str) -> Tuple[float, float]:
    """(dx, dy) in half-canvas units for an ENTRANCE start offset (y up positive)."""
    return {"left": (1.2, 0.0), "right": (-1.2, 0.0), "up": (0.0, -1.2), "down": (0.0, 1.2)}.get(direction, (1.2, 0.0))


def _motion(L: Dict[str, Any], fps: float) -> Dict[str, Any]:
    """Builds all time-dependent expressions of one layer (keyframes + animations + transition)."""
    ts = float(L["t_start"])
    te = ts + float(L["t_dur"])
    T = f"({ts:.4f}+on/{fps:.4f})"
    kf = L.get("kf") or {}

    def kfp(key):
        return [[ts + float(t), float(v)] for t, v in kf.get(key, [])]

    px = _pw(kfp("pos_x"), T, f"({float(L.get('pos_x', 0.0)):.5f})")
    py = _pw(kfp("pos_y"), T, f"({float(L.get('pos_y', 0.0)):.5f})")
    sx_b = float(L.get("scale_x", 1.0))
    sy_b = float(L.get("scale_y", 1.0))
    if kf.get("scale"):
        sx = sy = _pw(kfp("scale"), T, "1")
    else:
        sx = _pw(kfp("scale_x"), T, f"({sx_b:.5f})")
        sy = _pw(kfp("scale_y"), T, f"({sy_b:.5f})")
    rot = _pw(kfp("rotation"), T, f"({float(L.get('rotation', 0.0)):.5f})")
    alpha_kf = _pw(kfp("alpha"), "T", "") if kf.get("alpha") else ""

    mult: List[str] = []
    offx: List[str] = []
    offy: List[str] = []
    rots: List[str] = []
    fade_in: List[Tuple[float, float]] = []
    fade_out: List[Tuple[float, float]] = []

    def entrance(kind: str, direction: str, d: float):
        d = max(0.05, min(d, float(L["t_dur"]) / 2.0))
        r = _ramp(T, ts, d)
        if kind == "fade":
            fade_in.append((ts, d))
        elif kind == "zoom_in":
            mult.append(f"(0.5+0.5*{r})"); fade_in.append((ts, d))
        elif kind == "zoom_out":
            mult.append(f"(1.5-0.5*{r})"); fade_in.append((ts, d))
        elif kind == "slide":
            dx, dy = _dir_sign(direction or "left")
            if dx:
                offx.append(f"({dx:.3f}*(1-{r}))")
            if dy:
                offy.append(f"({dy:.3f}*(1-{r}))")
        elif kind in ("spin", "spin_in"):
            rots.append(f"(-180*(1-{r}))"); mult.append(f"(0.4+0.6*{r})"); fade_in.append((ts, d))
        elif kind == "dip":
            fade_in.append((ts, d))

    def exit_(kind: str, direction: str, d: float):
        d = max(0.05, min(d, float(L["t_dur"]) / 2.0))
        r = _ramp(T, te - d, d)
        if kind == "fade":
            fade_out.append((te - d, d))
        elif kind == "zoom_in":
            mult.append(f"(1+0.5*{r})"); fade_out.append((te - d, d))
        elif kind == "zoom_out":
            mult.append(f"(1-0.5*{r})"); fade_out.append((te - d, d))
        elif kind == "slide":
            dx, dy = _dir_sign(direction or "left")
            if dx:
                offx.append(f"({-dx:.3f}*{r})")
            if dy:
                offy.append(f"({-dy:.3f}*{r})")
        elif kind in ("spin", "spin_in"):
            rots.append(f"(180*{r})"); mult.append(f"(1-0.6*{r})"); fade_out.append((te - d, d))

    for an in L.get("anims") or []:
        spec = an.get("spec") or {}
        kind = spec.get("kind", "fade")
        typ = an.get("type", "in")
        d = float(an.get("dur", 0.5))
        if typ == "in":
            entrance(kind, spec.get("dir", ""), d)
        elif typ == "out":
            exit_(kind, spec.get("dir", ""), d)
        else:  # loop / combo
            if kind == "pulse":
                mult.append(f"(1+0.05*sin(2*PI*({T}-{ts:.4f})/0.8))")
            elif kind == "swing":
                rots.append(f"(6*sin(2*PI*({T}-{ts:.4f})/1.2))")
            elif kind == "spin_loop":
                rots.append(f"(360*({T}-{ts:.4f})/3)")
    ti = L.get("trans_in")
    if ti:
        d = float(ti.get("dur", 0.5))
        k = ti.get("kind", "dissolve")
        if k == "slide":
            entrance("slide", ti.get("dir", "left"), d)
        elif k == "zoom":
            entrance("zoom_out", "", d)
            mult.pop(); mult.append(f"(0.3+0.7*{_ramp(T, ts, d)})")
        elif k == "spin":
            entrance("spin", "", d)
        else:
            fade_in.append((ts, d))

    if mult:
        pm = "*".join(mult)
        sx = f"({sx})*{pm}"
        sy = f"({sy})*{pm}"
    if offx:
        px = f"({px})+" + "+".join(offx)
    if offy:
        py = f"({py})+" + "+".join(offy)
    if rots:
        rot = f"({rot})+" + "+".join(rots)
    return {"T": T, "px": px, "py": py, "sx": sx, "sy": sy, "rot": rot, "alpha_kf": alpha_kf,
            "fade_in": fade_in, "fade_out": fade_out,
            "dynamic": bool(kf or L.get("anims") or ti)}


def _scale_ref(L: Dict[str, Any]) -> float:
    """Largest scale the layer reaches (so the base bitmap is big enough)."""
    vals = [abs(float(L.get("scale_x", 1.0))), abs(float(L.get("scale_y", 1.0))), 1.0]
    for key in ("scale", "scale_x", "scale_y"):
        for _t, v in (L.get("kf") or {}).get(key, []):
            vals.append(abs(float(v)))
    for an in L.get("anims") or []:
        if (an.get("spec") or {}).get("kind") in ("zoom_in", "zoom_out"):
            vals.append(1.5)
    return min(max(vals), 3.0)


def layer_filters(L: Dict[str, Any], prefix: str, base_w: float, base_h: float, cw: int, ch: int,
                  fps: float, tag: str, is_text: bool = False) -> Tuple[List[str], str, str, str]:
    """
    Builds the filter chain that turns an input stream into an RGBA/YUV layer and
    returns (filters, out_label, overlay_x, overlay_y).  `prefix` is the already-open chain
    start, e.g. "[3:v]setpts=..."  (everything before scaling).
    """
    import math
    mo = _motion(L, fps)
    out: List[str] = []
    fx = [e["ffmpeg"] for e in (L.get("fx") or []) if e.get("ffmpeg")]
    mask = L.get("mask")
    dynamic = mo["dynamic"]
    flips = (["hflip"] if L.get("flip_h") else []) + (["vflip"] if L.get("flip_v") else [])

    if not dynamic:
        w, h = _even(base_w * float(L.get("scale_x", 1.0))), _even(base_h * float(L.get("scale_y", 1.0)))
        chain = [prefix, f"scale={w}:{h}:flags=bicubic", "setsar=1"] + flips + fx
        alpha = float(L.get("alpha", 1.0))
        rot = float(L.get("rotation", 0.0))
        need_alpha = alpha < 0.999 or abs(rot) > 0.01 or bool(mask) or is_text
        if mask:
            chain += ["format=yuva420p", f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='alpha(X,Y)*({_mask_expr(mask)})'"]
        if need_alpha:
            chain.append("format=rgba")
            if alpha < 0.999:
                chain.append(f"colorchannelmixer=aa={max(0.0, alpha):.3f}")
            if abs(rot) > 0.01:
                chain.append(f"rotate={math.radians(rot):.5f}:c=none:ow='ceil(hypot(iw,ih))':oh='ceil(hypot(iw,ih))'")
        else:
            chain.append("format=yuv420p")
        lbl = f"L{tag}"
        out.append(",".join(chain) + f"[{lbl}]")
        cx = cw / 2.0 + float(L.get("pos_x", 0.0)) * cw / 2.0
        cy = ch / 2.0 - float(L.get("pos_y", 0.0)) * ch / 2.0
        return out, lbl, f"{cx:.2f}-w/2", f"{cy:.2f}-h/2"

    # ---- dynamic layer: bitmap on a work canvas, transformed per frame with `perspective`
    ref = _scale_ref(L)
    w, h = _even(base_w * ref), _even(base_h * ref)
    # >=4px transparent margin: `perspective` clamps edge pixels, so the border must be see-through
    PW, PH = _even(max(cw, w + 8)), _even(max(ch, h + 8))
    T = mo["T"]
    chain = [prefix, f"fps={fps:.3f}", f"scale={w}:{h}:flags=bicubic", "setsar=1"] + flips + fx
    chain.append("format=yuva420p" if mask else "format=rgba")
    if mask:
        chain.append(f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='alpha(X,Y)*({_mask_expr(mask)})'")
        chain.append("format=rgba")
    chain.append(f"pad={PW}:{PH}:(ow-iw)/2:(oh-ih)/2:color=0x00000000")
    th = f"(({mo['rot']})*PI/180)"
    cxe = f"({PW}/2+({mo['px']})*{cw}/2)"
    cye = f"({PH}/2-({mo['py']})*{ch}/2)"
    sxe = f"(({mo['sx']})/{ref:.4f})"
    sye = f"(({mo['sy']})/{ref:.4f})"
    corners = []
    for a, b in ((-PW / 2.0, -PH / 2.0), (PW / 2.0, -PH / 2.0), (-PW / 2.0, PH / 2.0), (PW / 2.0, PH / 2.0)):
        X = f"{cxe}+({a:.1f})*{sxe}*cos({th})-({b:.1f})*{sye}*sin({th})"
        Y = f"{cye}+({a:.1f})*{sxe}*sin({th})+({b:.1f})*{sye}*cos({th})"
        corners.append((X, Y))
    pp = ":".join(f"x{i}='{corners[i][0]}':y{i}='{corners[i][1]}'" for i in range(4))
    chain.append(f"perspective={pp}:eval=frame:sense=destination:interpolation=linear")
    alpha = float(L.get("alpha", 1.0))
    if alpha < 0.999 and not mo["alpha_kf"]:
        chain.append(f"colorchannelmixer=aa={max(0.0, alpha):.3f}")
    if mo["alpha_kf"]:
        chain.append("format=yuva420p")
        chain.append(f"geq=lum='lum(X,Y)':cb='cb(X,Y)':cr='cr(X,Y)':a='alpha(X,Y)*clip({mo['alpha_kf']},0,1)'")
        chain.append("format=rgba")
    for st, d in mo["fade_in"]:
        chain.append(f"fade=t=in:st={st:.4f}:d={d:.4f}:alpha=1")
    for st, d in mo["fade_out"]:
        chain.append(f"fade=t=out:st={st:.4f}:d={d:.4f}:alpha=1")
    lbl = f"L{tag}"
    out.append(",".join(chain) + f"[{lbl}]")
    return out, lbl, f"{(cw - PW) / 2.0:.1f}", f"{(ch - PH) / 2.0:.1f}"


def build_command(
    plan: Dict[str, Any],
    media_paths: List[str],
    media_probe: Dict[int, Dict[str, Any]],
    output_path: str,
    work_dir: str,
    task_id: str,
    ffmpeg: str,
    encoder_args: List[str],
    out_w: int,
    out_h: int,
    fps: float,
    font_file_rel: str,
    include_text: bool,
    amix_normalize_flag: bool = True,
    text_mode: str = "png",
    font_abs: str = "",
) -> Tuple[List[str], str, List[str]]:
    """
    Builds the full ffmpeg command line for the timeline.
    Returns (cmd, filter_complex, temp_files_created).
    Every video/audio segment becomes its own input (-ss/-t seek) so the same media can be used many times.
    Layers with keyframes / animations / transitions are transformed per frame (perspective filter).
    """
    cw, ch = plan["canvas"]["width"], plan["canvas"]["height"]
    total = max(0.1, float(plan.get("duration", 0.0)))

    inputs: List[str] = []
    filters: List[str] = []
    in_count = 0

    filters.append(f"color=c=black:s={cw}x{ch}:r={fps:.3f}:d={total:.3f},format=yuv420p[base0]")
    cur = "base0"
    layer = 0

    segs = sorted(plan.get("videos", []), key=lambda s: (s.get("z", 0), s["t_start"]))
    audio_labels: List[str] = []

    for seg in segs:
        mi = seg["media_index"]
        path = media_paths[mi]
        kind = seg.get("kind", "video")
        pr = media_probe.get(mi, {})
        mw = pr.get("width") or seg.get("mat_w") or plan["media"][mi].get("width") or cw
        mh = pr.get("height") or seg.get("mat_h") or plan["media"][mi].get("height") or ch
        speed = max(0.05, float(seg.get("speed", 1.0)))
        t_start, t_dur = float(seg["t_start"]), float(seg["t_dur"])
        s_start, s_dur = float(seg.get("s_start", 0.0)), float(seg.get("s_dur", t_dur * speed))
        hold = max(0.0, float(seg.get("hold_after", 0.0)))

        idx = in_count
        if kind == "image":
            inputs += ["-loop", "1", "-framerate", f"{fps:.3f}", "-t", f"{t_dur + hold:.4f}", "-i", path]
            prefix = f"[{idx}:v]setpts=PTS-STARTPTS+{t_start:.4f}/TB"
        else:
            inputs += ["-ss", f"{s_start:.4f}", "-t", f"{s_dur:.4f}", "-i", path]
            pad_hold = f"tpad=stop_mode=clone:stop_duration={hold * speed:.4f}," if hold > 0 else ""
            prefix = f"[{idx}:v]{pad_hold}setpts=(PTS-STARTPTS)/{speed:.5f}+{t_start:.4f}/TB"
        in_count += 1

        fit = min(cw / float(mw), ch / float(mh))
        lf, lbl, ox, oy = layer_filters(seg, prefix, mw * fit, mh * fit, cw, ch, fps, f"v{layer}")
        filters += lf
        nxt = f"base{layer + 1}"
        filters.append(f"[{cur}][{lbl}]overlay=x='{ox}':y='{oy}':eof_action=pass:repeatlast=0:format=auto[{nxt}]")
        cur = nxt
        layer += 1

        if kind == "video" and pr.get("has_audio", False):
            vol = float(seg.get("volume", 1.0))
            delay_ms = int(round(t_start * 1000))
            achain = [f"[{idx}:a]asetpts=PTS-STARTPTS", atempo_chain(speed) if abs(speed - 1.0) > 1e-3 else "anull",
                      f"volume={vol:.3f}", "aresample=48000",
                      "aformat=sample_fmts=fltp:channel_layouts=stereo",
                      f"adelay={delay_ms}|{delay_ms}"]
            al = f"a{len(audio_labels)}"
            filters.append(",".join(achain) + f"[{al}]")
            audio_labels.append(al)

    # ---- timeline filters / effects (filter, effect & adjustment tracks): blend over a time window
    for gi, gf in enumerate(plan.get("global_fx", []) or []):
        g0 = float(gf["t_start"])
        g1 = g0 + float(gf["t_dur"])
        inten = max(0.05, min(1.0, float(gf.get("intensity", 1.0))))
        nxt = f"base{layer + 1}"
        filters.append(
            f"[{cur}]split[ga{gi}][gb{gi}];[gb{gi}]{gf['ffmpeg']},format=yuv420p[gc{gi}];"
            f"[ga{gi}][gc{gi}]blend=all_mode=normal:all_opacity={inten:.3f}:enable='between(t,{g0:.3f},{g1:.3f})'[{nxt}]")
        cur = nxt
        layer += 1

    # ---- standalone audio clips
    for seg in plan.get("audios", []):
        mi = seg["media_index"]
        path = media_paths[mi]
        speed = max(0.05, float(seg.get("speed", 1.0)))
        t_start, t_dur = float(seg["t_start"]), float(seg["t_dur"])
        s_start, s_dur = float(seg.get("s_start", 0.0)), float(seg.get("s_dur", t_dur * speed))
        idx = in_count
        inputs += ["-ss", f"{s_start:.4f}", "-t", f"{s_dur:.4f}", "-i", path]
        in_count += 1
        vol = float(seg.get("volume", 1.0))
        delay_ms = int(round(t_start * 1000))
        achain = [f"[{idx}:a]asetpts=PTS-STARTPTS", atempo_chain(speed) if abs(speed - 1.0) > 1e-3 else "anull",
                  f"volume={vol:.3f}", "aresample=48000",
                  "aformat=sample_fmts=fltp:channel_layouts=stereo",
                  f"adelay={delay_ms}|{delay_ms}"]
        al = f"a{len(audio_labels)}"
        filters.append(",".join(achain) + f"[{al}]")
        audio_labels.append(al)

    # ---- text layers
    text_files: List[str] = []
    if include_text and plan.get("texts"):
        base_px = min(cw, ch) / 1080.0 * TEXT_PX_PER_SIZE
        for ti, t in enumerate(plan.get("texts", [])):
            px = max(8, int(round(float(t.get("size", 15.0)) * base_px)))
            cx = cw / 2.0 + float(t.get("pos_x", 0.0)) * cw / 2.0
            cy = ch / 2.0 - float(t.get("pos_y", -0.8)) * ch / 2.0
            a = max(0.0, min(1.0, float(t.get("alpha", 1.0))))
            t0, t1 = float(t["t_start"]), float(t["t_start"]) + float(t["t_dur"])
            nxt = f"base{layer + 1}"
            if text_mode == "png":
                png_name = f"tl_{task_id}_t{ti}.png"
                png_path = os.path.join(work_dir, png_name)
                render_text_png(png_path, t["text"], px, t.get("color", [1, 1, 1]), font_abs)
                text_files.append(png_path)
                try:
                    from PIL import Image
                    with Image.open(png_path) as im:
                        tw, th_ = im.size
                except Exception:
                    tw, th_ = px * max(4, len(t["text"])), px * 2
                idx = in_count
                inputs += ["-loop", "1", "-framerate", f"{fps:.3f}", "-t", f"{t['t_dur']:.4f}", "-i", png_path]
                in_count += 1
                lf, lbl, ox, oy = layer_filters(t, f"[{idx}:v]setpts=PTS-STARTPTS+{t0:.4f}/TB", tw, th_, cw, ch, fps,
                                                f"t{ti}", is_text=True)
                filters += lf
                filters.append(f"[{cur}][{lbl}]overlay=x='{ox}':y='{oy}':eof_action=pass:repeatlast=0:format=auto[{nxt}]")
            else:  # drawtext (requires an FFmpeg build that contains the drawtext filter)
                tf_name = f"tl_{task_id}_t{ti}.txt"
                with open(os.path.join(work_dir, tf_name), "w", encoding="utf-8") as f:
                    f.write(t["text"])
                text_files.append(os.path.join(work_dir, tf_name))
                col = _hex_color(t.get("color", [1, 1, 1]))
                filters.append(
                    f"[{cur}]drawtext=fontfile='{font_file_rel}':textfile='{tf_name}':fontsize={px}:"
                    f"fontcolor={col}@{a:.2f}:borderw={max(1, px // 22)}:bordercolor=black@0.55:"
                    f"x='{cx:.2f}-text_w/2':y='{cy:.2f}-text_h/2':"
                    f"enable='between(t,{t0:.3f},{t1:.3f})'[{nxt}]"
                )
            cur = nxt
            layer += 1

    # ---- final video chain (resolution / pix_fmt)
    final_v = []
    if (out_w, out_h) != (cw, ch):
        final_v.append(f"scale={out_w}:{out_h}:force_original_aspect_ratio=decrease")
        final_v.append(f"pad={out_w}:{out_h}:(ow-iw)/2:(oh-ih)/2:color=black")
    final_v.append("format=yuv420p")
    filters.append(f"[{cur}]" + ",".join(final_v) + "[vout]")

    has_audio = len(audio_labels) > 0
    if has_audio:
        if len(audio_labels) == 1:
            filters.append(f"[{audio_labels[0]}]anull[aout]")
        else:
            ins = "".join(f"[{a}]" for a in audio_labels)
            norm = ":normalize=0" if amix_normalize_flag else ""
            filters.append(f"{ins}amix=inputs={len(audio_labels)}:duration=longest:dropout_transition=0{norm}[aout]")

    fc = ";".join(filters)

    cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", *inputs]
    if len(fc) > 20000:  # keep Windows command line under its limit
        script = os.path.join(work_dir, f"tl_{task_id}_graph.txt")
        with open(script, "w", encoding="utf-8") as f:
            f.write(fc)
        text_files.append(script)
        cmd += ["-filter_complex_script", os.path.basename(script)]
    else:
        cmd += ["-filter_complex", fc]
    cmd += ["-map", "[vout]"]
    if has_audio:
        cmd += ["-map", "[aout]"]
    cmd += [*encoder_args, "-r", f"{fps:.3f}"]
    if has_audio:
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    cmd += ["-t", f"{total:.3f}", "-movflags", "+faststart", "-progress", "pipe:1", "-nostats", output_path]
    return cmd, fc, text_files


def render_timeline(
    engine,
    plan: Dict[str, Any],
    media_paths: List[str],
    output_path: str,
    config: Dict[str, Any],
    task_id: str,
    progress_callback: Optional[Callable[[float, float, str, float, str], None]] = None,
    check_cancelled: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Runs the timeline render. `engine` is the RemoteExecutionEngine (ffmpeg path, NVENC info, log saver)."""
    start = time.time()
    work_dir = os.path.dirname(os.path.abspath(output_path))
    os.makedirs(work_dir, exist_ok=True)
    log_path = output_path.rsplit(".", 1)[0] + "_render_log.txt"
    log: List[str] = []

    def ev(text: str):
        log.append(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {text}")

    def fail(msg: str) -> Dict[str, Any]:
        ev(f"[ERROR] {msg}")
        engine._save_log_file(log_path, log)
        return {"success": False, "error": msg, "log_path": log_path,
                "log_file_name": os.path.basename(log_path), "logs_text": "\n".join(log)}

    ev("=" * 70)
    ev("CSC-334: REMOTE CAPCUT TIMELINE RENDER LOG (Computer B)")
    ev("=" * 70)
    ev(f"Server Node Hostname : {engine.sys_info.get('hostname')}")
    ev(f"Operating System     : {engine.sys_info.get('os')}")
    ev(f"CPU Cores            : {engine.sys_info.get('cpu_count')}")
    ev(f"GPU / NVENC          : {engine.sys_info.get('nvenc_status')}")
    ev(f"FFmpeg Binary        : {engine.ffmpeg_exe}")
    ev(f"CapCut Project       : {plan.get('name')}")
    c = plan["canvas"]
    ev(f"Project Canvas / FPS : {c['width']}x{c['height']} @ {plan.get('fps')} fps")
    ev(f"Timeline Length      : {plan.get('duration', 0):.2f}s")
    ev(f"Clips: video={len(plan.get('videos', []))} audio={len(plan.get('audios', []))} text={len(plan.get('texts', []))} media_files={len(media_paths)}")
    unsup = plan.get("unsupported") or {}
    warnings: List[str] = []
    approx = plan.get("approximated") or {}
    if approx:
        ev("Re-created with FFmpeg equivalents (similar look, not identical to CapCut): " +
           "; ".join(f"{k}: {', '.join(v)}" for k, v in approx.items()))
    if unsup:
        w = "Not reproduced on Computer B (no equivalent): " + ", ".join(f"{k}={v}" for k, v in unsup.items())
        warnings.append(w)
        ev(f"[WARNING] {w}")
    ev("-" * 70)

    if not plan.get("videos") and not plan.get("audios"):
        return fail("Render plan has no video or audio clips.")
    for i, p in enumerate(media_paths):
        if not os.path.isfile(p):
            return fail(f"Media file #{i} missing on server: {p}")

    # Probe media
    probe: Dict[int, Dict[str, Any]] = {}
    for i, p in enumerate(media_paths):
        probe[i] = probe_media(engine.ffmpeg_exe, p)
        ev(f"Media #{i}: {os.path.basename(p)} -> {probe[i]['width']}x{probe[i]['height']} audio={probe[i]['has_audio']} dur={probe[i]['duration']:.2f}s")

    # Output settings
    res_cfg = str(config.get("resolution", "project"))
    if "x" in res_cfg and res_cfg not in ("project", "original"):
        try:
            ow, oh = [int(v) for v in res_cfg.lower().split("x")]
            out_w, out_h = _even(ow), _even(oh)
        except Exception:
            out_w, out_h = c["width"], c["height"]
    else:
        out_w, out_h = c["width"], c["height"]
    fps_cfg = str(config.get("fps", "project")).replace(" fps", "").strip()
    try:
        fps = float(fps_cfg) if fps_cfg not in ("project", "original", "") else float(plan.get("fps", 30.0))
    except Exception:
        fps = float(plan.get("fps", 30.0))
    bitrate = str(config.get("bitrate", "6000k"))
    preset = str(config.get("preset", "fast"))
    mode = str(config.get("mode", "auto"))
    ev(f"Output: {out_w}x{out_h} @ {fps:g} fps | bitrate {bitrate} | preset {preset} | mode {mode}")

    use_nvenc = mode == "nvenc" or (mode == "auto" and engine.nvenc_available)

    # Text strategy: Pillow PNG overlay (works with every FFmpeg build) -> drawtext -> skip
    font_src = find_font()
    font_rel = ""
    text_mode = "none"
    if plan.get("texts"):
        try:
            import PIL  # noqa: F401
            text_mode = "png"
            ev(f"Text layers: {len(plan['texts'])} (Pillow PNG overlay, font: {font_src or 'Pillow default'})")
        except Exception:
            if font_src:
                font_rel = f"tl_{task_id}_font{os.path.splitext(font_src)[1]}"
                try:
                    shutil.copy2(font_src, os.path.join(work_dir, font_rel))
                    text_mode = "drawtext"
                    ev("Text layers: using FFmpeg drawtext (Pillow not installed)")
                except Exception:
                    font_rel = ""
            if text_mode == "none":
                w = "Neither Pillow nor a usable font is available; text layers will be skipped."
                warnings.append(w)
                ev(f"[WARNING] {w}")

    def make_encoder(nv: bool) -> List[str]:
        if nv:
            p = "p4" if preset in ("medium", "default") else ("p1" if preset == "ultrafast" else "p5")
            return ["-c:v", "h264_nvenc", "-preset", p, "-b:v", bitrate, "-pix_fmt", "yuv420p"]
        return ["-c:v", "libx264", "-preset", preset if preset in
                ("ultrafast", "superfast", "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow") else "fast",
                "-b:v", bitrate, "-threads", str(engine.sys_info.get("cpu_count", 4)), "-pix_fmt", "yuv420p"]

    total = max(0.1, float(plan.get("duration", 1.0)))
    cleanup: List[str] = []
    if font_rel:
        cleanup.append(os.path.join(work_dir, font_rel))

    def run_once(nv: bool, include_text: bool, amix_norm: bool) -> Tuple[int, str, str]:
        cmd, fc, tfiles = build_command(
            plan, media_paths, probe, output_path, work_dir, task_id, engine.ffmpeg_exe,
            make_encoder(nv), out_w, out_h, fps, font_rel, include_text, amix_norm,
            text_mode=text_mode, font_abs=font_src)
        cleanup.extend(tfiles)
        label = "NVIDIA NVENC (GPU Hardware)" if nv else "Multi-Threaded CPU (libx264)"
        ev(f"Assigned Engine      : {label}")
        ev(f"Filter graph size    : {len(fc)} chars")
        ev(f"FFmpeg Command       : {' '.join(cmd[:12])} ... {' '.join(cmd[-14:])}")
        ev("RENDER PROGRESS STREAM:")
        proc = subprocess.Popen(cmd, cwd=work_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                bufsize=1, universal_newlines=True, errors="replace",
                                creationflags=_no_window_flags())
        err_buf: List[str] = []
        t = threading.Thread(target=lambda: err_buf.append(proc.stderr.read() if proc.stderr else ""), daemon=True)
        t.start()
        cur_fps, cur_speed, last_pct = 0.0, "1.0x", -10.0
        for line in proc.stdout:
            if check_cancelled and check_cancelled():
                proc.kill()
                return -999, "", label
            line = line.strip()
            if line.startswith("fps="):
                try:
                    cur_fps = float(line.split("=")[1])
                except ValueError:
                    pass
            elif line.startswith("speed="):
                cur_speed = line.split("=")[1].strip()
            elif line.startswith("out_time_us="):
                try:
                    sec = int(line.split("=")[1]) / 1_000_000.0
                    pct = max(0.0, min(99.0, sec / total * 100.0))
                    try:
                        sp = float(cur_speed.replace("x", "")) if cur_speed not in ("N/A", "") else 1.0
                    except ValueError:
                        sp = 1.0
                    sp = sp if sp > 0 else 1.0
                    eta = max(0.0, (total - sec) / sp)
                    if pct - last_pct >= 10.0 or pct >= 98.0:
                        ev(f"Progress: {pct:5.1f}% | {sec:5.1f}s / {total:5.1f}s | Speed: {cur_speed} | FPS: {cur_fps:4.1f}")
                        last_pct = pct
                    if progress_callback:
                        progress_callback(pct, cur_fps, cur_speed, eta, f"Rendering CapCut timeline with {label} [{pct:.1f}%]")
                except (ValueError, ZeroDivisionError):
                    pass
            elif line == "progress=end":
                if progress_callback:
                    progress_callback(100.0, cur_fps, cur_speed, 0.0, "Timeline render complete")
        proc.wait()
        t.join(timeout=5)
        return proc.returncode, (err_buf[0] if err_buf else ""), label

    include_text = text_mode != "none" and bool(plan.get("texts"))
    amix_norm = True
    nv = use_nvenc
    attempts = 0
    rc, err, label = 0, "", ""
    try:
        while attempts < 5:
            attempts += 1
            rc, err, label = run_once(nv, include_text, amix_norm)
            if rc == -999:
                ev("[ABORT] Cancelled by client.")
                engine._save_log_file(log_path, log)
                return {"success": False, "error": "Task cancelled by client"}
            if rc == 0:
                break
            low = err.lower()
            ev(f"[ATTEMPT {attempts} FAILED] rc={rc} stderr: {err.strip()[:700]}")
            if nv and ("nvcuda" in low or "error while opening encoder" in low or "unknown encoder" in low
                       or "cannot load" in low or "no capable devices" in low or "openencodesessionex" in low):
                ev("[WARNING] NVENC unavailable -> switching to CPU libx264.")
                if progress_callback:
                    progress_callback(0.0, 0.0, "1.0x", 0.0, "NVENC unavailable. Retrying with CPU...")
                nv = False
                continue
            if amix_norm and re.search(r"option 'normalize' not found|unrecognized option 'normalize'", low):
                ev("[WARNING] This FFmpeg has no amix 'normalize' option -> retrying without it.")
                amix_norm = False
                continue
            if include_text and text_mode == "drawtext" and re.search(
                    r"no such filter: 'drawtext'|error initializing filter 'drawtext'|cannot find a valid font|could not load font", low):
                w = "drawtext failed on this FFmpeg build; text layers were skipped."
                warnings.append(w)
                ev(f"[WARNING] {w}")
                include_text = False
                continue
            break
    finally:
        for p in cleanup:
            try:
                if os.path.isfile(p):
                    os.remove(p)
            except Exception:
                pass

    if rc != 0:
        ev(f"[FFMPEG STDERR] {err[:1500]}")
        return fail(f"FFmpeg timeline render failed (code {rc}): {err[:300].strip() or 'unknown error'}")

    from utils import compute_sha256, format_bytes
    dur = time.time() - start
    out_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
    out_sha = compute_sha256(output_path) if out_size > 0 else "N/A"
    ev("-" * 70)
    ev("TIMELINE RENDER RESULTS:")
    ev(f"- Status        : SUCCESS")
    ev(f"- Render time   : {dur:.3f}s (attempts: {attempts})")
    ev(f"- Output file   : {output_path}")
    ev(f"- Output size   : {format_bytes(out_size)}")
    ev(f"- Output SHA-256: {out_sha}")
    for w in warnings:
        ev(f"- WARNING       : {w}")
    ev("=" * 70)
    engine._save_log_file(log_path, log)
    return {
        "success": True, "engine": label, "duration": dur, "output_size": out_size, "output_sha256": out_sha,
        "log_path": log_path, "log_file_name": os.path.basename(log_path), "logs_text": "\n".join(log),
        "warnings": warnings, "resolution": f"{out_w}x{out_h}", "bitrate": bitrate,
    }
