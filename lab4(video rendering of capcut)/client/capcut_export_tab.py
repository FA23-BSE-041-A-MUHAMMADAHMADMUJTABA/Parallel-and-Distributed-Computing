"""
================================================================================
CSC-334: Parallel and Distributed Computing
Lab 4: Custom Distributed Task Offloading & Remote GPU Rendering System
Module: client/capcut_export_tab.py
Description: Separate GUI page  "CapCut Export -> Computer B".
             1. Reads your CapCut project (timeline) from the CapCut drafts folder.
             2. Sends the timeline + the media it uses to Computer B.
             3. Computer B renders it (NVENC GPU / CPU) and sends the finished
                video back to Computer A (SHA-256 verified).
             Optional "Auto-start on Export" hook: starts the same job by itself
             when CapCut begins writing a new export file.
================================================================================
"""

import os
import re
import sys
import time
import threading
import subprocess
from typing import Dict, Any, Optional
from tkinter import filedialog, messagebox
import customtkinter as ctk

import capcut_bridge as cb
from network_client import OffloadingClient
from utils import format_bytes, format_time

TAB_TITLE = "🎞️ CapCut Export → Computer B"


def _open_path(path: str) -> None:
    """Opens a file/folder with the OS default app (Windows: startfile)."""
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def _safe_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name or "capcut_project"


def _unique_path(folder: str, base: str, ext: str = ".mp4") -> str:
    p = os.path.join(folder, base + ext)
    i = 2
    while os.path.exists(p):
        p = os.path.join(folder, f"{base}_{i}{ext}")
        i += 1
    return p


class CapCutExportTabMixin:
    """Adds the 'CapCut Export -> Computer B' page to TaskOffloaderApp."""

    # ------------------------------------------------------------------
    # state
    # ------------------------------------------------------------------
    def _init_capcut_export_state(self):
        self.cx_drafts_root = cb.default_drafts_dir()
        self.cx_drafts = []
        self.cx_plan: Optional[Dict[str, Any]] = None
        self.cx_busy = False
        self.cx_cancel = False
        self.cx_last_output = ""
        self.cx_last_log = ""
        exp = cb.default_export_dir()
        if not os.path.isdir(exp):
            exp = os.path.join(self.download_output_dir, "capcut_exports")
        os.makedirs(exp, exist_ok=True)
        self.cx_export_dir = exp
        self.cx_hook_active = False
        self.cx_hook_known = set()
        self.cx_hook_count = 0

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_export_tab(self):
        self._init_capcut_export_state()
        container = ctk.CTkFrame(self.tab_export, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=8, pady=4)
        container.columnconfigure(0, weight=1)
        container.columnconfigure(1, weight=1)
        container.rowconfigure(0, weight=1)

        # ================= LEFT: project, settings, buttons =================
        left = ctk.CTkScrollableFrame(container, corner_radius=10)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 6), pady=2)

        ctk.CTkLabel(left, text="🎞️ 1. Your CapCut Project", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color="#93c5fd").pack(anchor="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(
            left, justify="left", text_color="#94a3b8", font=ctk.CTkFont(size=11),
            text="Edit in CapCut as usual. Computer B re-creates your TIMELINE (cuts, order, speed, volume,\n"
                 "position/scale/rotation, keyframes, text, audio, transitions, animations, filters, effects,\n"
                 "masks) with FFmpeg. CapCut's own effect packs are closed-source, so they are re-created as\n"
                 "close look-alikes; anything with no equivalent is listed below."
        ).pack(anchor="w", padx=12, pady=(0, 8))

        ctk.CTkLabel(left, text="📂 CapCut drafts folder:", font=ctk.CTkFont(size=12, weight="bold")
                     ).pack(anchor="w", padx=12, pady=(2, 2))
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(0, 6))
        self.cx_root_entry = ctk.CTkEntry(row, font=ctk.CTkFont(size=11))
        self.cx_root_entry.insert(0, self.cx_drafts_root)
        self.cx_root_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(row, text="Browse", width=70, command=self._cx_browse_root).pack(side="left", padx=(0, 4))
        ctk.CTkButton(row, text="🔄", width=40, fg_color="#2563eb", hover_color="#1d4ed8",
                      command=self._cx_refresh_drafts).pack(side="left")

        self.cx_draft_combo = ctk.CTkComboBox(left, values=["Scanning..."], width=360, command=self._cx_on_select_draft)
        self.cx_draft_combo.pack(anchor="w", padx=12, pady=(0, 4))
        self.cx_auto_latest = ctk.CTkCheckBox(left, text="Always use the most recently edited project",
                                              font=ctk.CTkFont(size=11))
        self.cx_auto_latest.select()
        self.cx_auto_latest.pack(anchor="w", padx=12, pady=(0, 6))

        self.cx_summary = ctk.CTkTextbox(left, height=96, font=ctk.CTkFont(family="Consolas", size=10),
                                         fg_color=("#111827", "#030712"), text_color="#cbd5e1", wrap="word")
        self.cx_summary.pack(fill="x", padx=12, pady=(0, 10))
        self.cx_summary.insert("end", "Scanning for CapCut projects...")
        self.cx_summary.configure(state="disabled")

        ctk.CTkLabel(left, text="⚙️ 2. Render settings (on Computer B)", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color="#93c5fd").pack(anchor="w", padx=12, pady=(6, 4))
        grid = ctk.CTkFrame(left, fg_color="transparent")
        grid.pack(fill="x", padx=12, pady=(0, 6))

        def combo(r, c, label, values, default, width=150):
            ctk.CTkLabel(grid, text=label, font=ctk.CTkFont(size=11)).grid(row=r, column=c * 2, sticky="w", padx=(0, 6), pady=3)
            cbx = ctk.CTkComboBox(grid, values=values, width=width)
            cbx.set(default)
            cbx.grid(row=r, column=c * 2 + 1, sticky="w", padx=(0, 12), pady=3)
            return cbx

        self.cx_res = combo(0, 0, "Resolution", ["project", "3840x2160", "1920x1080", "1280x720", "854x480"], "project")
        self.cx_fps = combo(0, 1, "Frame rate", ["project", "24", "30", "60"], "project", 90)
        self.cx_bitrate = combo(1, 0, "Bitrate", ["3000k", "6000k", "8000k", "12000k", "20000k"], "8000k")
        self.cx_preset = combo(1, 1, "Preset", ["ultrafast", "fast", "medium", "slow", "p4"], "fast", 90)
        self.cx_mode = combo(2, 0, "Engine", ["auto", "nvenc", "cpu"], "auto")

        ctk.CTkLabel(left, text="💾 Rendered video is saved to (Computer A):", font=ctk.CTkFont(size=12, weight="bold")
                     ).pack(anchor="w", padx=12, pady=(8, 2))
        orow = ctk.CTkFrame(left, fg_color="transparent")
        orow.pack(fill="x", padx=12, pady=(0, 8))
        self.cx_out_entry = ctk.CTkEntry(orow, font=ctk.CTkFont(size=11))
        self.cx_out_entry.insert(0, self.cx_export_dir)
        self.cx_out_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(orow, text="Browse", width=70, command=self._cx_browse_out).pack(side="left")

        self.cx_export_btn = ctk.CTkButton(
            left, text="🚀 Export on Computer B  (render there → video comes back here)",
            font=ctk.CTkFont(size=13, weight="bold"), fg_color="#10b981", hover_color="#059669", height=40,
            command=lambda: self._cx_start_export(auto=False))
        self.cx_export_btn.pack(fill="x", padx=12, pady=(4, 4))
        self.cx_cancel_btn = ctk.CTkButton(left, text="⏹ Cancel", fg_color="#dc2626", hover_color="#b91c1c",
                                           height=28, command=self._cx_cancel, state="disabled")
        self.cx_cancel_btn.pack(fill="x", padx=12, pady=(0, 12))

        # --- auto hook
        ctk.CTkLabel(left, text="🔔 3. Auto-start when I click Export in CapCut", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color="#93c5fd").pack(anchor="w", padx=12, pady=(6, 2))
        ctk.CTkLabel(
            left, justify="left", text_color="#94a3b8", font=ctk.CTkFont(size=11),
            text="Set CapCut's export folder below. The moment CapCut creates a new export file there,\n"
                 "Computer B starts rendering your latest project. Tip: cancel CapCut's own export\n"
                 "(it would only use this PC's CPU/GPU again) and wait for Computer B's result."
        ).pack(anchor="w", padx=12, pady=(0, 6))
        hrow = ctk.CTkFrame(left, fg_color="transparent")
        hrow.pack(fill="x", padx=12, pady=(0, 6))
        self.cx_watch_entry = ctk.CTkEntry(hrow, font=ctk.CTkFont(size=11))
        self.cx_watch_entry.insert(0, self.cx_export_dir)
        self.cx_watch_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(hrow, text="Browse", width=70, command=self._cx_browse_watch).pack(side="left")
        self.cx_hook_btn = ctk.CTkButton(left, text="🟢 Activate Auto-Start on Export", fg_color="#2563eb",
                                         hover_color="#1d4ed8", height=34, command=self._cx_toggle_hook)
        self.cx_hook_btn.pack(fill="x", padx=12, pady=(2, 4))
        self.cx_hook_lbl = ctk.CTkLabel(left, text="🔴 Auto-start: OFF", font=ctk.CTkFont(size=11, weight="bold"),
                                        text_color="#f87171")
        self.cx_hook_lbl.pack(anchor="w", padx=12, pady=(0, 12))

        # ================= RIGHT: progress, results, log =================
        right = ctk.CTkScrollableFrame(container, corner_radius=10)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 0), pady=2)

        ctk.CTkLabel(right, text="📊 Live progress", font=ctk.CTkFont(size=14, weight="bold"),
                     text_color="#93c5fd").pack(anchor="w", padx=12, pady=(10, 4))
        self.cx_phase_lbl = ctk.CTkLabel(right, text="Idle. Press 'Export on Computer B'.",
                                         font=ctk.CTkFont(size=12), wraplength=420, justify="left")
        self.cx_phase_lbl.pack(anchor="w", padx=12, pady=(0, 4))
        self.cx_bar = ctk.CTkProgressBar(right, height=16)
        self.cx_bar.set(0.0)
        self.cx_bar.pack(fill="x", padx=12, pady=(0, 6))
        self.cx_metrics = ctk.CTkLabel(right, text="FPS: -- | Speed: -- | ETA: --", font=ctk.CTkFont(size=11),
                                       text_color="#94a3b8")
        self.cx_metrics.pack(anchor="w", padx=12, pady=(0, 2))
        self.cx_integrity = ctk.CTkLabel(right, text="SHA-256: --", font=ctk.CTkFont(size=11, weight="bold"),
                                         text_color="#94a3b8")
        self.cx_integrity.pack(anchor="w", padx=12, pady=(0, 8))

        brow = ctk.CTkFrame(right, fg_color="transparent")
        brow.pack(fill="x", padx=12, pady=(0, 8))
        self.cx_play_btn = ctk.CTkButton(brow, text="▶️ Play", width=90, state="disabled", command=self._cx_play)
        self.cx_play_btn.pack(side="left", padx=(0, 6))
        self.cx_folder_btn = ctk.CTkButton(brow, text="📂 Open Folder", width=110, fg_color="#334155",
                                           hover_color="#1e293b", command=self._cx_open_folder)
        self.cx_folder_btn.pack(side="left", padx=(0, 6))
        self.cx_log_btn = ctk.CTkButton(brow, text="📄 Server Log", width=100, fg_color="#334155",
                                        hover_color="#1e293b", state="disabled", command=self._cx_open_log)
        self.cx_log_btn.pack(side="left")

        ctk.CTkLabel(right, text="⚠️ Effects report (Computer B):", font=ctk.CTkFont(size=12, weight="bold")
                     ).pack(anchor="w", padx=12, pady=(6, 2))
        self.cx_warn = ctk.CTkLabel(right, text="--", font=ctk.CTkFont(size=11), text_color="#fbbf24",
                                    wraplength=420, justify="left")
        self.cx_warn.pack(anchor="w", padx=12, pady=(0, 8))

        ctk.CTkLabel(right, text="📡 CapCut Export log:", font=ctk.CTkFont(size=12, weight="bold")
                     ).pack(anchor="w", padx=12, pady=(6, 2))
        self.cx_log_box = ctk.CTkTextbox(right, height=220, font=ctk.CTkFont(family="Consolas", size=10),
                                         fg_color=("#111827", "#030712"), text_color="#a7f3d0")
        self.cx_log_box.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        self.cx_log_box.configure(state="disabled")

        self._cx_log("CapCut Export page ready. Start the server on Computer B, then press Export.")
        self.after(600, self._cx_refresh_drafts)

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def _cx_log(self, text: str):
        stamp = time.strftime("%H:%M:%S")

        def _do():
            try:
                self.cx_log_box.configure(state="normal")
                self.cx_log_box.insert("end", f"[{stamp}] {text}\n")
                self.cx_log_box.see("end")
                self.cx_log_box.configure(state="disabled")
            except Exception:
                pass
        self.run_on_ui(_do)
        self.log(f"[CAPCUT EXPORT] {text}")

    @staticmethod
    def _cx_warn_text(plan: Dict[str, Any]) -> str:
        parts = []
        if plan.get("unmapped"):
            parts.append("NOT reproduced: " + "; ".join(plan["unmapped"][:6]) + ("..." if len(plan["unmapped"]) > 6 else ""))
        if plan.get("approximated"):
            parts.append("Look-alike on B: " + "; ".join(f"{k}: {', '.join(v[:3])}" for k, v in plan["approximated"].items()))
        return "\n".join(parts) or "none detected"

    def _cx_set_warn(self, plan: Dict[str, Any]):
        import theme
        self.cx_warn.configure(text=self._cx_warn_text(plan),
                               text_color=theme.P["warning"] if plan.get("unmapped") else theme.P["text2"])

    def _cx_set_summary(self, text: str):
        self.cx_summary.configure(state="normal")
        self.cx_summary.delete("1.0", "end")
        self.cx_summary.insert("end", text)
        self.cx_summary.configure(state="disabled")

    def _cx_browse_root(self):
        d = filedialog.askdirectory(title="Select CapCut drafts folder (com.lveditor.draft)")
        if d:
            self.cx_root_entry.delete(0, "end")
            self.cx_root_entry.insert(0, d)
            self._cx_refresh_drafts()

    def _cx_browse_out(self):
        d = filedialog.askdirectory(title="Where should the rendered video be saved?")
        if d:
            self.cx_out_entry.delete(0, "end")
            self.cx_out_entry.insert(0, d)

    def _cx_browse_watch(self):
        d = filedialog.askdirectory(title="Select the folder CapCut exports into")
        if d:
            self.cx_watch_entry.delete(0, "end")
            self.cx_watch_entry.insert(0, d)

    def _cx_refresh_drafts(self):
        root = self.cx_root_entry.get().strip()
        self.cx_drafts = cb.scan_drafts(root)
        if not self.cx_drafts:
            self.cx_draft_combo.configure(values=["No CapCut projects found"])
            self.cx_draft_combo.set("No CapCut projects found")
            self._cx_set_summary("No CapCut project found in:\n" + root +
                                 "\n\nOpen CapCut once on this PC, or use Browse to point to the 'com.lveditor.draft' folder "
                                 "(or a folder that directly contains your projects).")
            self.cx_plan = None
            return
        vals = [f"{d['id']}   (edited {d['modified']})" for d in self.cx_drafts]
        self.cx_draft_combo.configure(values=vals)
        self.cx_draft_combo.set(vals[0])
        self._cx_on_select_draft(vals[0])
        self._cx_log(f"Found {len(self.cx_drafts)} CapCut project(s).")

    def _cx_selected_draft_dir(self) -> str:
        if not self.cx_drafts:
            return ""
        if self.cx_auto_latest.get():
            return self.cx_drafts[0]["path"]
        sel = self.cx_draft_combo.get()
        for d in self.cx_drafts:
            if sel.startswith(d["id"]):
                return d["path"]
        return self.cx_drafts[0]["path"]

    def _cx_on_select_draft(self, _choice=None):
        path = self._cx_selected_draft_dir()
        if not path:
            return
        plan = cb.parse_draft(path)
        self.cx_plan = plan
        self._cx_set_summary(cb.plan_summary(plan))
        self._cx_set_warn(plan)

    # ------------------------------------------------------------------
    # export
    # ------------------------------------------------------------------
    def _cx_cancel(self):
        if self.cx_busy:
            self.cx_cancel = True
            self._cx_log("Cancel requested...")

    def _cx_set_busy(self, busy: bool):
        self.cx_busy = busy
        self.cx_export_btn.configure(state="disabled" if busy else "normal")
        self.cx_cancel_btn.configure(state="normal" if busy else "disabled")

    def _cx_start_export(self, auto: bool = False, export_stem: str = ""):
        if self.cx_busy:
            if not auto:
                messagebox.showwarning("Busy", "A CapCut export is already running.")
            return
        draft_dir = self._cx_selected_draft_dir()
        if auto:
            # re-scan so we use the project edited most recently (the one being exported)
            self.cx_drafts = cb.scan_drafts(self.cx_root_entry.get().strip())
            draft_dir = self._cx_selected_draft_dir()
        if not draft_dir:
            if not auto:
                messagebox.showerror("No project", "No CapCut project selected/found.")
            else:
                self._cx_log("Export detected, but no CapCut project was found.")
            return

        plan = cb.parse_draft(draft_dir)
        self.cx_plan = plan
        self.run_on_ui(lambda: self._cx_set_summary(cb.plan_summary(plan)))
        if not plan.get("ok"):
            msg = cb.plan_summary(plan)
            self._cx_log("Cannot export: " + msg.replace("\n", " "))
            if not auto:
                messagebox.showerror("Cannot read project", msg)
            return
        if plan["missing_media"]:
            msg = "These source files are missing on this PC:\n" + "\n".join(plan["missing_media"])
            self._cx_log("Cannot export: " + msg.replace("\n", " | "))
            if not auto:
                messagebox.showerror("Media missing", msg)
            return
        try:
            wire, files = cb.build_wire_plan(plan)
        except Exception as e:
            self._cx_log(f"Cannot build render plan: {e}")
            if not auto:
                messagebox.showerror("Error", str(e))
            return

        host = self.ip_entry.get().strip()
        try:
            port = int(self.port_entry.get().strip())
        except ValueError:
            messagebox.showerror("Error", "Invalid port number (set it on the first page).")
            return

        out_dir = self.cx_out_entry.get().strip() or self.cx_export_dir
        base = _safe_name(export_stem or plan["name"]) + "_ComputerB"
        final_path = _unique_path(out_dir, base)
        out_name = os.path.basename(final_path)
        if self.cx_hook_active:
            self.cx_hook_known.add(out_name)           # never re-trigger on our own result
            self.cx_hook_known.add("." + out_name)

        cfg = {
            "resolution": self.cx_res.get(), "bitrate": self.cx_bitrate.get(), "preset": self.cx_preset.get(),
            "mode": self.cx_mode.get(), "fps": self.cx_fps.get()
        }
        self.cx_cancel = False
        self._cx_set_busy(True)
        self.cx_bar.set(0.0)
        self.cx_integrity.configure(text="SHA-256: --", text_color="#94a3b8")
        self.cx_play_btn.configure(state="disabled")
        self.cx_log_btn.configure(state="disabled")
        self._cx_set_warn(plan)
        total_mb = sum(os.path.getsize(f) for f in files)
        self._cx_log(f"▶ Exporting '{plan['name']}' on Computer B ({host}:{port}) — {len(files)} media file(s), "
                     f"{format_bytes(total_mb)}, {plan['duration']:.1f}s timeline.")

        def on_progress(p: Dict[str, Any]):
            phase = p.get("phase")
            pct = float(p.get("percent", 0.0))
            if phase == "upload":
                frac = 0.15 * pct / 100.0
            elif phase == "render":
                frac = 0.15 + 0.80 * pct / 100.0
            elif phase == "download":
                frac = 0.97
            else:
                frac = 0.0
            status = p.get("status", "")

            def _u():
                self.cx_bar.set(max(0.0, min(1.0, frac)))
                self.cx_phase_lbl.configure(text=status)
                if phase == "render":
                    self.cx_metrics.configure(
                        text=f"FPS: {p.get('fps', 0)} | Speed: {p.get('speed', '--')} | ETA: {p.get('eta_seconds', 0)}s")
            self.run_on_ui(_u)

        def work():
            client = OffloadingClient(host=host, port=port)
            try:
                res = client.offload_capcut_timeline(
                    wire, files, out_dir, out_name, cfg,
                    progress_callback=on_progress, cancel_check=lambda: self.cx_cancel)
                self.cx_last_output = res["local_output_path"]
                self.cx_last_log = res.get("local_log_path", "")
                if self.cx_hook_active:
                    self.cx_hook_known.add(os.path.basename(res["local_output_path"]))

                def _done():
                    self.cx_bar.set(1.0)
                    self.cx_phase_lbl.configure(text=f"✅ Done! Saved on Computer A: {res['local_output_path']}")
                    self.cx_integrity.configure(
                        text="SHA-256: VERIFIED ✔" if res["checksum_verified"] else "SHA-256: MISMATCH ✖",
                        text_color="#4ade80" if res["checksum_verified"] else "#f87171")
                    self.cx_play_btn.configure(state="normal")
                    if res.get("local_log_path"):
                        self.cx_log_btn.configure(state="normal")
                    if res.get("warnings"):
                        self.cx_warn.configure(text="\n".join(res["warnings"]), text_color="#B7791F")
                self.run_on_ui(_done)
                self._cx_log(
                    f"✅ Rendered on {res['engine']} in {format_time(res['remote_compute_duration_sec'])} "
                    f"(upload {format_time(res['upload_duration_sec'])}, download {format_time(res['download_duration_sec'])}, "
                    f"total {format_time(res['total_turnaround_sec'])}).")
                self._cx_log(f"💾 Saved on Computer A: {res['local_output_path']}")
                if not auto:
                    self.run_on_ui(lambda: messagebox.showinfo(
                        "Export finished",
                        f"Rendered on Computer B and saved here:\n{res['local_output_path']}"))
            except InterruptedError:
                self._cx_log("⏹ Export cancelled.")
                self.run_on_ui(lambda: self.cx_phase_lbl.configure(text="Cancelled."))
            except Exception as e:
                self._cx_log(f"❌ Export failed: {e}")
                err = str(e)
                self.run_on_ui(lambda: self.cx_phase_lbl.configure(text=f"❌ {err}"))
                if not auto:
                    self.run_on_ui(lambda: messagebox.showerror("Export failed", err))
            finally:
                try:
                    client.disconnect()
                except Exception:
                    pass
                self.run_on_ui(lambda: self._cx_set_busy(False))

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------------
    # result buttons
    # ------------------------------------------------------------------
    def _cx_play(self):
        if self.cx_last_output and os.path.exists(self.cx_last_output):
            try:
                _open_path(self.cx_last_output)
            except Exception as e:
                self._cx_log(f"Could not open video: {e}")

    def _cx_open_folder(self):
        folder = os.path.dirname(self.cx_last_output) if self.cx_last_output else self.cx_out_entry.get().strip()
        if folder and os.path.isdir(folder):
            try:
                _open_path(folder)
            except Exception as e:
                self._cx_log(f"Could not open folder: {e}")

    def _cx_open_log(self):
        if self.cx_last_log and os.path.exists(self.cx_last_log):
            try:
                _open_path(self.cx_last_log)
            except Exception as e:
                self._cx_log(f"Could not open log: {e}")

    # ------------------------------------------------------------------
    # auto-start hook (watches CapCut's export folder)
    # ------------------------------------------------------------------
    def _cx_toggle_hook(self):
        if self.cx_hook_active:
            self.cx_hook_active = False
            self.cx_hook_btn.configure(text="🟢 Activate Auto-Start on Export", fg_color="#2563eb", hover_color="#1d4ed8")
            self.cx_hook_lbl.configure(text="🔴 Auto-start: OFF", text_color="#f87171")
            self._cx_log("Auto-start OFF.")
            return
        folder = self.cx_watch_entry.get().strip()
        if not folder:
            messagebox.showerror("Folder needed", "Choose the folder CapCut exports into.")
            return
        os.makedirs(folder, exist_ok=True)
        try:
            self.cx_hook_known = set(os.listdir(folder))
        except Exception:
            self.cx_hook_known = set()
        self.cx_hook_active = True
        self.cx_hook_btn.configure(text="🛑 Stop Auto-Start", fg_color="#dc2626", hover_color="#b91c1c")
        self.cx_hook_lbl.configure(text=f"🟢 Auto-start: ON — watching {folder}", text_color="#4ade80")
        self._cx_log(f"Auto-start ON. Click Export in CapCut (target folder: {folder}).")
        threading.Thread(target=self._cx_hook_loop, args=(folder,), daemon=True).start()

    def _cx_hook_loop(self, folder: str):
        while self.cx_hook_active:
            time.sleep(0.7)
            try:
                names = os.listdir(folder)
            except Exception:
                continue
            for name in names:
                if not self.cx_hook_active:
                    return
                if name in self.cx_hook_known or name.startswith("."):
                    continue
                self.cx_hook_known.add(name)
                if name.lower().endswith("_render_log.txt") or name.endswith(".part"):
                    continue
                self.cx_hook_count += 1
                stem = os.path.splitext(name)[0]
                stem = re.sub(r"\.(mp4|mov)$", "", stem, flags=re.I)
                self._cx_log(f"🔔 CapCut Export detected ('{name}'). Starting render on Computer B...")
                self.run_on_ui(lambda s=stem: self._cx_start_export(auto=True, export_stem=s))
                break
