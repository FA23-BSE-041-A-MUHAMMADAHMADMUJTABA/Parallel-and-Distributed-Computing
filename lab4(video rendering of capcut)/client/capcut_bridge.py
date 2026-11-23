"""
================================================================================
CSC-334: Parallel and Distributed Computing
Lab 4: Custom Distributed Task Offloading & Remote GPU Rendering System
Module: client/capcut_bridge.py
Description: CapCut draft discovery + timeline reader (Computer A).
             Turns a CapCut project (draft_content.json) into a portable
             "render plan" that Computer B can render with FFmpeg (NVENC / CPU).

IMPORTANT (honest scope):
  CapCut's own render engine is closed-source and cannot be run remotely.
  This module reads the CapCut *timeline* (clips, trims/splits, order, speed,
  volume, scale/position, text, audio) and Computer B re-creates it.
  CapCut-proprietary effects, animations, transitions, filters, stickers and
  masks are DETECTED and REPORTED, but are NOT reproduced on Computer B.
================================================================================
"""

import os
import re
import json
import time
import fx_map
from typing import Dict, Any, List, Optional, Tuple

US = 1_000_000.0  # CapCut stores all times in microseconds

VIDEO_EXT = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".flv", ".ts")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".gif")

PLACEHOLDER_RE = re.compile(r"##_draftpath_placeholder_[^#]*_##")


# ----------------------------------------------------------------------------
# Draft folder discovery
# ----------------------------------------------------------------------------
def default_drafts_dir() -> str:
    """Default CapCut drafts folder on Windows (…/CapCut/User Data/Projects/com.lveditor.draft)."""
    local = os.environ.get("LOCALAPPDATA", "")
    if local:
        return os.path.join(local, "CapCut", "User Data", "Projects", "com.lveditor.draft")
    return os.path.join(os.path.expanduser("~"), "AppData", "Local", "CapCut",
                        "User Data", "Projects", "com.lveditor.draft")


def default_export_dir() -> str:
    """CapCut's usual export folder (…/Videos/CapCut)."""
    return os.path.join(os.environ.get("USERPROFILE", os.path.expanduser("~")), "Videos", "CapCut")


def _candidate_json_files(draft_dir: str) -> List[str]:
    """All files that may hold the timeline of a draft (newest layout first)."""
    cands = []
    tl = os.path.join(draft_dir, "Timelines")
    if os.path.isdir(tl):
        for sub in sorted(os.listdir(tl)):
            for name in ("draft_content.json", "draft_info.json"):
                p = os.path.join(tl, sub, name)
                if os.path.isfile(p):
                    cands.append(p)
    for name in ("draft_content.json", "draft_info.json"):
        p = os.path.join(draft_dir, name)
        if os.path.isfile(p):
            cands.append(p)
    # newest file first
    cands.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return cands


def load_draft_json(draft_dir: str) -> Tuple[Optional[Dict[str, Any]], str, str]:
    """
    Loads the draft timeline JSON.
    Returns (data, file_path, error). `error` is "" on success, or
    "ENCRYPTED" / "NOT_FOUND" / "CORRUPT: ..." otherwise.
    """
    files = _candidate_json_files(draft_dir)
    if not files:
        return None, "", "NOT_FOUND"
    last_err = "NOT_FOUND"
    for p in files:
        try:
            with open(p, "rb") as f:
                raw = f.read()
        except Exception as e:
            last_err = f"CORRUPT: {e}"
            continue
        head = raw.lstrip()[:1]
        if head != b"{":
            last_err = "ENCRYPTED"   # binary / base64 payload (JianYing 6+, template drafts)
            continue
        try:
            data = json.loads(raw.decode("utf-8", errors="replace"))
        except Exception as e:
            last_err = f"CORRUPT: {e}"
            continue
        if isinstance(data, dict) and "tracks" in data:
            return data, p, ""
        last_err = "CORRUPT: no 'tracks' key"
    return None, files[0], last_err


def scan_drafts(drafts_root: str) -> List[Dict[str, Any]]:
    """Lists CapCut draft projects (folders) newest-modified first with a quick summary."""
    out = []
    if not drafts_root or not os.path.isdir(drafts_root):
        return out
    for item in os.listdir(drafts_root):
        p = os.path.join(drafts_root, item)
        if item.startswith(".") or not os.path.isdir(p):
            continue
        if not _candidate_json_files(p):
            continue
        files = _candidate_json_files(p)
        mtime = max(os.path.getmtime(f) for f in files)
        out.append({"id": item, "path": p, "mtime": mtime,
                    "modified": time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime))})
    out.sort(key=lambda d: d["mtime"], reverse=True)
    return out


# ----------------------------------------------------------------------------
# Timeline parsing
# ----------------------------------------------------------------------------
def _resolve_media_path(raw_path: str, draft_dir: str) -> str:
    """Resolves a material path: handles CapCut placeholders & relative paths."""
    if not raw_path:
        return ""
    cands = []
    if PLACEHOLDER_RE.search(raw_path):
        rest = PLACEHOLDER_RE.sub("", raw_path).lstrip("/\\")
        cands.append(os.path.join(draft_dir, rest))
        cands.append(os.path.join(os.path.dirname(draft_dir), rest))
    else:
        cands.append(raw_path)
        if not os.path.isabs(raw_path):
            cands.append(os.path.join(draft_dir, raw_path))
    for c in cands:
        n = os.path.normpath(c)
        if os.path.exists(n):
            return n
    return os.path.normpath(cands[0])


def _text_from_material(mat: Dict[str, Any]) -> Tuple[str, Optional[List[float]], float]:
    """Extracts (text, rgb[0..1] or None, size) from a CapCut text material."""
    text, color, size = "", None, 15.0
    content = mat.get("content", "")
    parsed = None
    if isinstance(content, str) and content.strip().startswith("{"):
        try:
            parsed = json.loads(content)
        except Exception:
            parsed = None
    elif isinstance(content, dict):
        parsed = content
    if parsed:
        text = parsed.get("text", "") or ""
        styles = parsed.get("styles") or []
        if styles and isinstance(styles[0], dict):
            st = styles[0]
            try:
                size = float(st.get("size", size))
            except Exception:
                pass
            try:
                col = st["fill"]["content"]["solid"]["color"]
                if isinstance(col, list) and len(col) >= 3:
                    color = [float(col[0]), float(col[1]), float(col[2])]
            except Exception:
                pass
    else:
        text = re.sub(r"<[^>]+>", "", str(content))
    if not text:
        text = mat.get("base_content", "") or ""
    if mat.get("font_size"):
        try:
            size = float(mat["font_size"])
        except Exception:
            pass
    if color is None and mat.get("text_color"):
        h = str(mat["text_color"]).lstrip("#")
        if len(h) == 6:
            try:
                color = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
            except Exception:
                pass
    return text, color, size


def parse_draft(draft_dir: str) -> Dict[str, Any]:
    """
    Reads a CapCut draft and returns a render plan + report:
      {
        "ok": bool, "error": str, "draft_dir": str, "name": str,
        "canvas": {"width","height"}, "fps": float, "duration": seconds,
        "media":   [ {"index","path","kind","exists","width","height","has_audio"?} ],
        "videos":  [ segment dicts ],  "audios": [...],  "texts": [...],
        "unsupported": {"effects": n, "animations": n, "transitions": n, ...},
        "missing_media": [paths]
      }
    Everything in "videos/audios/texts" is plain JSON (no file paths) so it can
    be sent to Computer B; media files are referenced by "media_index".
    """
    plan: Dict[str, Any] = {
        "ok": False, "error": "", "draft_dir": draft_dir,
        "name": os.path.basename(draft_dir.rstrip("/\\")),
        "canvas": {"width": 1920, "height": 1080}, "fps": 30.0, "duration": 0.0,
        "media": [], "videos": [], "audios": [], "texts": [],
        "unsupported": {}, "missing_media": [], "source_json": ""
    }
    data, jpath, err = load_draft_json(draft_dir)
    plan["source_json"] = jpath
    if err:
        plan["error"] = err
        return plan

    # --- global settings
    cc = data.get("canvas_config") or {}
    w, h = int(cc.get("width") or 1920), int(cc.get("height") or 1080)
    plan["canvas"] = {"width": max(2, w - w % 2), "height": max(2, h - h % 2)}
    try:
        plan["fps"] = float(data.get("fps") or 30.0)
    except Exception:
        plan["fps"] = 30.0
    if plan["fps"] <= 0:
        plan["fps"] = 30.0
    plan["duration"] = float(data.get("duration") or 0) / US
    if data.get("name"):
        plan["name"] = str(data["name"])

    mats = data.get("materials") or {}

    def index_by_id(key: str) -> Dict[str, Dict[str, Any]]:
        return {m["id"]: m for m in (mats.get(key) or []) if isinstance(m, dict) and "id" in m}

    videos_m = index_by_id("videos")
    audios_m = index_by_id("audios")
    texts_m = index_by_id("texts")
    speeds_m = index_by_id("speeds")

    # --- media table (deduplicated by resolved path)
    media: List[Dict[str, Any]] = []
    path_to_index: Dict[str, int] = {}

    def media_index(mat: Dict[str, Any], fallback_kind: str) -> int:
        p = _resolve_media_path(mat.get("path", ""), draft_dir)
        key = os.path.normcase(p)
        if key in path_to_index:
            return path_to_index[key]
        ext = os.path.splitext(p)[1].lower()
        mtype = str(mat.get("type", "")).lower()
        if mtype in ("photo", "image") or ext in IMAGE_EXT:
            kind = "image"
        elif fallback_kind == "audio" or ext in (".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg"):
            kind = "audio"
        else:
            kind = "video"
        exists = os.path.isfile(p)
        entry = {"index": len(media), "path": p, "name": os.path.basename(p), "kind": kind,
                 "exists": exists, "width": int(mat.get("width") or 0),
                 "height": int(mat.get("height") or 0),
                 "size": os.path.getsize(p) if exists else 0}
        media.append(entry)
        path_to_index[key] = entry["index"]
        if not exists and p not in plan["missing_media"]:
            plan["missing_media"].append(p)
        return entry["index"]

    unsup: Dict[str, int] = {}
    approx: Dict[str, List[str]] = {}
    unmapped: List[str] = []

    def bump(key: str, name: str = ""):
        unsup[key] = unsup.get(key, 0) + 1
        if name and name not in unmapped:
            unmapped.append(f"{key}: {name}")

    def note_approx(key: str, name: str):
        lst = approx.setdefault(key, [])
        if name and name not in lst:
            lst.append(name)

    anims_m = index_by_id("material_animations")
    trans_m = index_by_id("transitions")
    masks_m = index_by_id("masks")
    stickers_m = index_by_id("stickers")
    fx_m: Dict[str, Dict[str, Any]] = {}
    for key in ("video_effects", "effects", "filters", "material_colors"):
        fx_m.update(index_by_id(key))

    def mat_name(m: Dict[str, Any]) -> str:
        return str(m.get("name") or m.get("effect_name") or m.get("material_name") or "").strip()

    def mat_params(m: Dict[str, Any]) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for ap in (m.get("adjust_params") or []):
            if isinstance(ap, dict) and "name" in ap:
                try:
                    out[str(ap["name"]).lower()] = float(ap.get("value", 0.0))
                except Exception:
                    pass
        for k in ("value", "intensity", "strength"):
            if m.get(k) is not None:
                try:
                    out["value"] = float(m[k])
                except Exception:
                    pass
                break
        return out

    def expand_fx(m: Dict[str, Any]) -> List[Dict[str, Any]]:
        """One material -> list of {name, params, intensity, ffmpeg} (ffmpeg None = not reproducible)."""
        name = mat_name(m)
        params = mat_params(m)
        res: List[Dict[str, Any]] = []
        adj_names = ("brightness", "contrast", "saturation", "sharpen", "temperature", "tint", "fade",
                     "highlight", "shadow", "vignette", "grain", "exposure", "hue")
        adj = [(k, v) for k, v in params.items() if k in adj_names and abs(v) > 1e-6]
        if adj and (str(m.get("type", "")).lower() in ("adjust", "") or not name or name.lower() in adj_names or "adjust" in name.lower()):
            for k, v in adj:
                ff = fx_map.map_effect(k, {"value": v})
                res.append({"name": k, "ffmpeg": ff, "intensity": 1.0})
            return res
        ff = fx_map.map_effect(name, params)
        inten = params.get("value", 1.0)
        inten = 1.0 if inten is None or inten <= 0 or inten > 1.0 else inten
        res.append({"name": name or "(unnamed)", "ffmpeg": ff, "intensity": float(inten)})
        return res

    KF_MAP = {"KFTypePositionX": "pos_x", "KFTypePositionY": "pos_y", "KFTypeScaleX": "scale_x",
              "KFTypeScaleY": "scale_y", "KFTypeUniformScale": "scale", "KFTypeRotation": "rotation",
              "KFTypeAlpha": "alpha"}

    def parse_keyframes(seg: Dict[str, Any]) -> Dict[str, List[List[float]]]:
        kf: Dict[str, List[List[float]]] = {}
        for item in seg.get("common_keyframes") or []:
            prop = KF_MAP.get(item.get("property_type", ""))
            if not prop:
                if item.get("property_type"):
                    bump("keyframes", str(item.get("property_type")))
                continue
            pts = []
            for k in item.get("keyframe_list") or []:
                vals = k.get("values") or []
                if not vals:
                    continue
                try:
                    pts.append([float(k.get("time_offset", 0)) / US, float(vals[0])])
                except Exception:
                    pass
            pts.sort()
            if pts:
                kf[prop] = pts
        return kf

    def parse_refs(seg: Dict[str, Any], is_video: bool):
        """animations, clip effects, transition, mask referenced by a segment."""
        anims, fx, trans, mask = [], [], None, None
        for ref in seg.get("extra_material_refs") or []:
            if ref in anims_m:
                for a in (anims_m[ref].get("animations") or []):
                    nm = str(a.get("name", ""))
                    typ = str(a.get("type", "in"))
                    spec = fx_map.map_animation(nm, typ)
                    if spec is None:
                        bump("animations", nm)
                        continue
                    note_approx("animations", nm)
                    anims.append({"type": typ.lower(), "name": nm, "spec": spec,
                                  "dur": float(a.get("duration", 500000)) / US,
                                  "start": float(a.get("start", 0)) / US})
            elif ref in trans_m and is_video:
                t = trans_m[ref]
                spec = fx_map.map_transition(mat_name(t))
                trans = {"name": mat_name(t), "dur": float(t.get("duration", 500000)) / US, **spec}
                note_approx("transitions", mat_name(t))
            elif ref in masks_m and is_video:
                mk = masks_m[ref]
                cfg = mk.get("config") or {}
                mtype = str(mk.get("type") or mk.get("name") or "").lower()
                shape = ("circle" if "circle" in mtype or "ellip" in mtype else
                         "rect" if "rect" in mtype or "square" in mtype else
                         "linear" if "linear" in mtype or "split" in mtype else None)
                if shape is None:
                    bump("masks", mtype)
                else:
                    def g(k, d=0.0):
                        try:
                            return float(cfg.get(k, d))
                        except Exception:
                            return d
                    mask = {"shape": shape, "cx": g("centerX"), "cy": g("centerY"),
                            "w": g("width", 0.5) or 0.5, "h": g("height", 0.5) or 0.5,
                            "feather": g("feather"), "invert": bool(cfg.get("invert", False)),
                            "rot": g("rotation")}
                    note_approx("masks", mtype)
            elif ref in fx_m:
                for e in expand_fx(fx_m[ref]):
                    if e["ffmpeg"]:
                        note_approx("effects", e["name"])
                        fx.append(e)
                    else:
                        bump("effects", e["name"])
        return anims, fx, trans, mask

    # --- tracks & segments
    z = 0
    track_no = 0
    for track in data.get("tracks") or []:
        ttype = str(track.get("type", "")).lower()
        track_no += 1
        for seg in track.get("segments") or []:
            if not isinstance(seg, dict):
                continue
            if seg.get("visible") is False and ttype in ("video", "text", "sticker"):
                continue
            tr = seg.get("target_timerange") or {}
            sr = seg.get("source_timerange") or {}
            t_start = float(tr.get("start", 0)) / US
            t_dur = float(tr.get("duration", 0)) / US
            if t_dur <= 0:
                continue
            mid = seg.get("material_id")
            speed = float(seg.get("speed") or 1.0)
            for ref in seg.get("extra_material_refs") or []:
                if ref in speeds_m:
                    try:
                        speed = float(speeds_m[ref].get("speed", speed))
                    except Exception:
                        pass
            if speed <= 0:
                speed = 1.0
            vol = seg.get("volume")
            vol = 1.0 if vol is None else float(vol)
            clip = seg.get("clip") or {}
            scale = clip.get("scale") or {}
            trans = clip.get("transform") or {}
            kf = parse_keyframes(seg)

            if ttype in ("video", "sticker") and (mid in videos_m or mid in stickers_m):
                is_stk = ttype == "sticker"
                m = stickers_m[mid] if is_stk else videos_m[mid]
                if is_stk:
                    sp = m.get("path") or m.get("source_path") or ""
                    if not sp or os.path.splitext(str(sp))[1].lower() not in IMAGE_EXT:
                        bump("stickers", mat_name(m) or str(m.get("resource_id", "")))
                        continue
                    m = dict(m, path=sp, type="photo")
                mi = media_index(m, "video")
                anims, fx, trans_spec, mask = parse_refs(seg, True)
                s_start = float(sr.get("start", 0)) / US
                s_dur = float(sr.get("duration", t_dur * speed)) / US
                vseg = {
                    "media_index": mi, "kind": media[mi]["kind"],
                    "t_start": t_start, "t_dur": t_dur,
                    "s_start": s_start, "s_dur": s_dur, "speed": speed, "volume": vol,
                    "scale_x": float(scale.get("x", 1.0) or 1.0),
                    "scale_y": float(scale.get("y", 1.0) or 1.0),
                    "pos_x": float(trans.get("x", 0.0) or 0.0),
                    "pos_y": float(trans.get("y", 0.0) or 0.0),
                    "alpha": float(clip.get("alpha", 1.0) if clip.get("alpha") is not None else 1.0),
                    "rotation": float(clip.get("rotation", 0.0) or 0.0),
                    "flip_h": bool((clip.get("flip") or {}).get("horizontal", False)),
                    "flip_v": bool((clip.get("flip") or {}).get("vertical", False)),
                    "mat_w": int(m.get("width") or 0), "mat_h": int(m.get("height") or 0),
                    "z": z, "track": track_no, "kf": kf, "anims": anims, "fx": fx, "mask": mask,
                    "trans_out": trans_spec, "trans_in": None, "hold_after": 0.0
                }
                plan["videos"].append(vseg)
                z += 1
            elif ttype == "audio" and mid in audios_m:
                m = audios_m[mid]
                mi = media_index(m, "audio")
                plan["audios"].append({
                    "media_index": mi,
                    "t_start": t_start, "t_dur": t_dur,
                    "s_start": float(sr.get("start", 0)) / US,
                    "s_dur": float(sr.get("duration", t_dur * speed)) / US,
                    "speed": speed, "volume": vol
                })
            elif ttype == "text" and mid in texts_m:
                txt, color, size = _text_from_material(texts_m[mid])
                if txt.strip():
                    anims, _fx, _t, _mk = parse_refs(seg, False)
                    plan["texts"].append({
                        "text": txt, "t_start": t_start, "t_dur": t_dur,
                        "size": size, "color": color or [1.0, 1.0, 1.0],
                        "pos_x": float(trans.get("x", 0.0) or 0.0),
                        "pos_y": float(trans.get("y", -0.8) if trans.get("y") is not None else -0.8),
                        "alpha": float(clip.get("alpha", 1.0) if clip.get("alpha") is not None else 1.0),
                        "scale_x": float(scale.get("x", 1.0) or 1.0), "scale_y": float(scale.get("y", 1.0) or 1.0),
                        "rotation": float(clip.get("rotation", 0.0) or 0.0),
                        "kf": kf, "anims": anims
                    })
            elif ttype in ("effect", "filter", "adjust"):
                m = fx_m.get(mid)
                if not m:
                    continue
                for e in expand_fx(m):
                    if e["ffmpeg"]:
                        note_approx("filters" if ttype != "effect" else "effects", e["name"])
                        plan.setdefault("global_fx", []).append({
                            "name": e["name"], "ffmpeg": e["ffmpeg"], "intensity": e["intensity"],
                            "t_start": t_start, "t_dur": t_dur})
                    else:
                        bump("filters" if ttype != "effect" else "effects", e["name"])

    # --- transitions: link each video segment to the next one on the same track
    by_track: Dict[int, List[Dict[str, Any]]] = {}
    for v in plan["videos"]:
        by_track.setdefault(v["track"], []).append(v)
    for segs in by_track.values():
        segs.sort(key=lambda s: s["t_start"])
        for i, sgm in enumerate(segs[:-1]):
            t = sgm.get("trans_out")
            nxt = segs[i + 1]
            if t and abs((sgm["t_start"] + sgm["t_dur"]) - nxt["t_start"]) < 0.15:
                d = max(0.1, min(float(t["dur"]), nxt["t_dur"] * 0.9))
                nxt["trans_in"] = dict(t, dur=d)
                sgm["hold_after"] = d
        for sgm in segs:
            sgm.pop("trans_out", None)

    plan["media"] = media
    plan["unsupported"] = {k: v for k, v in unsup.items() if v}
    plan["unmapped"] = unmapped
    plan["approximated"] = {k: v for k, v in approx.items() if v}

    # Real project length = furthest end of any supported segment
    ends = [s["t_start"] + s["t_dur"] for s in plan["videos"]] + \
           [s["t_start"] + s["t_dur"] for s in plan["audios"]] + \
           [s["t_start"] + s["t_dur"] for s in plan["texts"]]
    if ends:
        plan["duration"] = max(ends)
    if not plan["videos"] and not plan["audios"]:
        plan["error"] = "EMPTY: no supported video/audio clips found in this draft."
        return plan
    plan["ok"] = True
    return plan


def plan_summary(plan: Dict[str, Any]) -> str:
    """Human readable multi-line summary of a parsed draft."""
    if plan.get("error") == "ENCRYPTED":
        return ("This draft is ENCRYPTED (JianYing 6+ / downloaded template).\n"
                "Use CapCut International with a locally created project.")
    if plan.get("error") and not plan.get("ok"):
        return f"Cannot read draft: {plan['error']}"
    c = plan["canvas"]
    lines = [
        f"Project: {plan['name']}   Canvas: {c['width']}x{c['height']} @ {plan['fps']:.0f} fps   Length: {plan['duration']:.2f}s",
        f"Video clips: {len(plan['videos'])} | Audio clips: {len(plan['audios'])} | Text layers: {len(plan['texts'])} | Media files: {len(plan['media'])}",
    ]
    if plan["missing_media"]:
        lines.append(f"MISSING media: {', '.join(os.path.basename(m) for m in plan['missing_media'])}")
    if plan.get("approximated"):
        lines.append("Re-created on B (similar look, not identical): " +
                     "; ".join(f"{k}: {', '.join(v[:4])}{'...' if len(v) > 4 else ''}" for k, v in plan["approximated"].items()))
    if plan["unsupported"]:
        lines.append("Cannot be reproduced on B: " + ", ".join(f"{k}={v}" for k, v in plan["unsupported"].items()))
    elif not plan.get("approximated"):
        lines.append("All timeline features detected are supported on Computer B.")
    return "\n".join(lines)


def build_wire_plan(plan: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """
    Produces (plan_for_wire, files_to_upload): a JSON-safe copy without local paths,
    and the ordered list of existing media files to stream to Computer B.
    Only media that is actually used by the timeline is uploaded.
    """
    used = sorted({s["media_index"] for s in plan["videos"]} | {s["media_index"] for s in plan["audios"]})
    missing = [plan["media"][i]["path"] for i in used if not os.path.isfile(plan["media"][i]["path"])]
    if missing:
        raise FileNotFoundError("Source media missing on this PC: " + ", ".join(missing))
    remap = {old: new for new, old in enumerate(used)}
    files = [plan["media"][i]["path"] for i in used]
    wire = {
        "name": plan["name"], "canvas": plan["canvas"], "fps": plan["fps"],
        "duration": plan["duration"], "unsupported": plan["unsupported"],
        "approximated": plan.get("approximated", {}), "global_fx": plan.get("global_fx", []),
        "media": [{"index": remap[i], "name": plan["media"][i]["name"], "kind": plan["media"][i]["kind"],
                   "width": plan["media"][i]["width"], "height": plan["media"][i]["height"]} for i in used],
        "videos": [dict(s, media_index=remap[s["media_index"]]) for s in plan["videos"]],
        "audios": [dict(s, media_index=remap[s["media_index"]]) for s in plan["audios"]],
        "texts": plan["texts"],
    }
    return wire, files
