"""
================================================================================
CSC-334: Parallel and Distributed Computing
Lab 4: Custom Distributed Task Offloading & Remote GPU Rendering System
Module: client/network_client.py
Description: Robust Network Client handling handshake, ping, streaming & checksums.
================================================================================
"""

import os
import sys
import time
import socket
import hashlib
import uuid
from typing import Dict, Any, Tuple, Optional, Callable

from protocol import (
    MsgType, send_packet, send_json, read_packet, read_json,
    CHUNK_SIZE, SOCKET_TIMEOUT, PROTOCOL_VERSION,
    DISCOVERY_PORT, DISCOVERY_MAGIC, DISCOVERY_RESP
)
from utils import compute_sha256, format_bytes


class OffloadingClient:
    """
    Client-side communication manager:
    - Task 1: Performs handshake and ping latency check with remote worker.
    - Task 4: Chunked file streaming with SHA-256 verification and progress streaming.
    """
    def __init__(self, host: str = "127.0.0.1", port: int = 5000):
        self.host = host
        self.port = port
        self.client_id = f"client_{uuid.uuid4().hex[:8]}"
        self.sock: Optional[socket.socket] = None
        self.worker_info: Dict[str, Any] = {}
        self.is_connected = False

    @staticmethod
    def discover_server(timeout: float = 2.0) -> Optional[Dict[str, Any]]:
        """
        Auto-detects the Remote Worker Server IP across LAN, Wi-Fi, Direct Wire, and Localhost.
        Uses dual mechanisms:
        1. Fast Zero-Config UDP Broadcast Probe & Beacon Listener on DISCOVERY_PORT (5005).
        2. Rapid TCP port probe fallback across subnets, ARP table, and candidate IPs.
        """
        import json
        import concurrent.futures

        # -------------------------------------------------------------
        # Mechanism 1: UDP Broadcast Discovery Probe
        # -------------------------------------------------------------
        udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            udp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            udp_sock.bind(("", 0))
            udp_sock.settimeout(0.4)

            broadcast_targets = [
                "255.255.255.255",
                "127.0.0.1",
                "192.168.1.255",
                "192.168.43.255",
                "169.254.255.255"
            ]
            try:
                from utils import get_all_local_ips
                for my_ip in get_all_local_ips():
                    if my_ip != "127.0.0.1" and "." in my_ip:
                        parts = my_ip.split(".")
                        broadcast_targets.append(f"{parts[0]}.{parts[1]}.{parts[2]}.255")
            except Exception:
                pass

            for target in set(broadcast_targets):
                try:
                    udp_sock.sendto(DISCOVERY_MAGIC, (target, DISCOVERY_PORT))
                except Exception:
                    pass

            t_end = time.time() + (timeout * 0.6)
            while time.time() < t_end:
                try:
                    data, addr = udp_sock.recvfrom(2048)
                    if data and (b"DC_DISCOVERY_PONG" in data or b"tcp_port" in data):
                        resp = json.loads(data.decode("utf-8", errors="ignore"))
                        srv_ip = addr[0]
                        if srv_ip == "0.0.0.0":
                            srv_ip = "127.0.0.1"
                        return {
                            "ip": srv_ip,
                            "port": resp.get("tcp_port", 5000),
                            "hostname": resp.get("hostname", "Remote Server"),
                            "cpu_count": resp.get("cpu_count", 4),
                            "nvenc_status": resp.get("nvenc_status", "N/A"),
                            "method": "Zero-Config UDP Broadcast"
                        }
                except socket.timeout:
                    continue
                except Exception:
                    break
        except Exception:
            pass
        finally:
            try:
                udp_sock.close()
            except Exception:
                pass

        # -------------------------------------------------------------
        # Mechanism 2: Fast Parallel TCP Probe Fallback
        # -------------------------------------------------------------
        candidate_ips = ["127.0.0.1", "192.168.1.20", "192.168.1.1"]

        # Parse ARP table for active neighbor devices on LAN / Wi-Fi
        try:
            import subprocess, re
            arp_out = subprocess.run(["arp", "-a"], capture_output=True, text=True, timeout=2).stdout
            for match in re.finditer(r"(\d+\.\d+\.\d+\.\d+)", arp_out):
                ip = match.group(1)
                if not ip.endswith(".255") and not ip.startswith("224.") and not ip.startswith("239."):
                    candidate_ips.append(ip)
        except Exception:
            pass

        # If on a /24 subnet (like Wi-Fi 192.168.43.x), add candidate subnet IPs
        try:
            from utils import get_all_local_ips
            for my_ip in get_all_local_ips():
                if my_ip.startswith("192.168.") or my_ip.startswith("10."):
                    prefix = my_ip.rsplit(".", 1)[0]
                    for offset in range(1, 40):
                        candidate_ips.append(f"{prefix}.{offset}")
        except Exception:
            pass

        unique_candidates = []
        for c in candidate_ips:
            if c not in unique_candidates:
                unique_candidates.append(c)

        def _test_tcp(ip):
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(0.3)
                res = s.connect_ex((ip, 5000))
                s.close()
                if res == 0:
                    return ip
            except Exception:
                pass
            return None

        with concurrent.futures.ThreadPoolExecutor(max_workers=30) as executor:
            for ip in executor.map(_test_tcp, unique_candidates):
                if ip:
                    return {
                        "ip": ip,
                        "port": 5000,
                        "hostname": "Remote Server Node",
                        "cpu_count": 4,
                        "nvenc_status": "Active",
                        "method": "Fast TCP Port Probe"
                    }

        return None

    def connect(self, timeout: float = 5.0) -> bool:
        """Establishes TCP connection to the remote worker node."""
        self.disconnect()
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(timeout)
            self.sock.connect((self.host, self.port))
            self.is_connected = True
            return True
        except socket.timeout:
            self.disconnect()
            raise ConnectionError(
                f"Connection to {self.host}:{self.port} TIMED OUT.\n"
                f"Possible causes:\n"
                f"  • Windows Firewall on Server is blocking Port {self.port}\n"
                f"  • Static IP not set (check for 169.254.x.x APIPA addresses)\n"
                f"  • LAN cable not properly connected"
            )
        except ConnectionRefusedError:
            self.disconnect()
            raise ConnectionError(
                f"Connection to {self.host}:{self.port} REFUSED.\n"
                f"The Server application is not running on Computer B.\n"
                f"Start the Server first: run_server.bat or python server_daemon.py"
            )
        except OSError as e:
            self.disconnect()
            err_code = getattr(e, 'winerror', 0) or getattr(e, 'errno', 0)
            if err_code == 10065 or err_code == 113:
                raise ConnectionError(
                    f"Host {self.host} is UNREACHABLE (No route to host).\n"
                    f"Both computers must be on the same subnet:\n"
                    f"  • Computer A: 192.168.1.10 / 255.255.255.0\n"
                    f"  • Computer B: 192.168.1.20 / 255.255.255.0\n"
                    f"Set Static IP: ncpa.cpl > Ethernet > IPv4 Properties"
                )
            raise ConnectionError(f"Could not connect to Remote Worker at {self.host}:{self.port} -> {e}")
        except Exception as e:
            self.disconnect()
            raise ConnectionError(f"Could not connect to Remote Worker at {self.host}:{self.port} -> {e}")

    def disconnect(self) -> None:
        """Closes the socket connection safely."""
        self.is_connected = False
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def perform_handshake(self) -> Dict[str, Any]:
        """
        TASK 1: Handshake Protocol
        Sends client info, verifies worker protocol version, and retrieves worker capabilities.
        """
        if not self.is_connected or not self.sock:
            self.connect()

        handshake_payload = {
            "client_id": self.client_id,
            "protocol_version": PROTOCOL_VERSION,
            "timestamp": time.time()
        }
        send_json(self.sock, MsgType.HANDSHAKE_SYN, handshake_payload)

        msg_type, ack_data = read_json(self.sock)
        if msg_type != MsgType.HANDSHAKE_ACK:
            raise ValueError(f"Handshake failed. Expected HANDSHAKE_ACK, got {msg_type!r}")

        self.worker_info = ack_data
        return ack_data

    def measure_ping_latency(self, num_samples: int = 3) -> float:
        """
        TASK 1: Latency / Ping Check
        Calculates average round-trip time (RTT) in milliseconds.
        """
        if not self.is_connected or not self.sock:
            self.connect()

        latencies = []
        for _ in range(num_samples):
            t_start = time.time()
            send_json(self.sock, MsgType.PING_REQ, {"client_timestamp": t_start})
            msg_type, pong = read_json(self.sock)
            if msg_type == MsgType.PONG_RESP:
                rtt = (time.time() - t_start) * 1000.0  # ms
                latencies.append(rtt)
            time.sleep(0.05)

        avg_latency = sum(latencies) / len(latencies) if latencies else 0.0
        return round(avg_latency, 2)

    def offload_video_transcode(
        self,
        input_file: Any,
        output_dir: str,
        render_config: Dict[str, Any],
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None
    ) -> Dict[str, Any]:
        """
        TASK 2 & 4: Submits video transcoding task to remote GPU worker.
        Supports single video transcode or multi-part video concatenation.
        Transfers asset(s) with SHA-256 verification, receives progress, downloads output.
        """
        if isinstance(input_file, (list, tuple)):
            input_files = [str(f) for f in input_file]
        else:
            input_files = [str(input_file)]

        if not input_files:
            raise ValueError("No input video files provided.")

        for f in input_files:
            if not os.path.exists(f):
                raise FileNotFoundError(f"Input file not found: {f}")

        is_concat = len(input_files) > 1
        file_sizes = []
        file_hashes = []

        # Calculate SHA-256 for all parts
        for idx, fpath in enumerate(input_files):
            if progress_callback:
                if is_concat:
                    progress_callback({"status": f"Computing SHA-256 checksum for part {idx+1}/{len(input_files)}...", "percent": 0.0})
                else:
                    progress_callback({"status": "Computing SHA-256 input checksum...", "percent": 0.0})
            f_sha = compute_sha256(fpath)
            file_hashes.append(f_sha)
            file_sizes.append(os.path.getsize(fpath))

        total_file_size = sum(file_sizes)
        task_id = f"task_{uuid.uuid4().hex[:8]}"

        if is_concat:
            out_base_name = f"combined_{os.path.splitext(os.path.basename(input_files[0]))[0]}.mp4"
        else:
            out_base_name = os.path.basename(input_files[0])

        if not self.is_connected or not self.sock:
            self.connect()
            self.perform_handshake()

        # 1. Submit Job Metadata
        if progress_callback:
            if is_concat:
                progress_callback({"status": f"Submitting concatenation job ({len(input_files)} parts) to remote worker...", "percent": 0.0})
            else:
                progress_callback({"status": "Submitting job configuration to remote worker...", "percent": 0.0})

        job_meta = {
            "task_id": task_id,
            "task_type": "video_transcode",
            "is_concat": is_concat,
            "file_name": out_base_name,
            "file_size": total_file_size,
            "sha256": file_hashes[0] if not is_concat else "",
            "files": [
                {
                    "index": i,
                    "file_name": os.path.basename(fpath),
                    "file_size": file_sizes[i],
                    "sha256": file_hashes[i]
                }
                for i, fpath in enumerate(input_files)
            ],
            "config": render_config
        }

        try:
            send_json(self.sock, MsgType.JOB_SUBMIT, job_meta)
        except (OSError, ConnectionError):
            self.connect()
            self.perform_handshake()
            send_json(self.sock, MsgType.JOB_SUBMIT, job_meta)

        # Wait for worker acceptance
        msg_type, ack = read_json(self.sock)
        if msg_type != MsgType.JOB_ACCEPTED:
            raise ConnectionError(f"Worker did not accept job: {ack}")

        # 2. Stream File Asset(s) to Worker
        upload_start = time.time()
        sent_total_bytes = 0

        for i, fpath in enumerate(input_files):
            fsize = file_sizes[i]
            fhash = file_hashes[i]
            fname = os.path.basename(fpath)

            with open(fpath, "rb") as f:
                while chunk := f.read(CHUNK_SIZE):
                    if cancel_check and cancel_check():
                        send_json(self.sock, MsgType.CANCEL_REQ, {"task_id": task_id})
                        raise InterruptedError("Job cancelled by user.")

                    send_packet(self.sock, MsgType.FILE_CHUNK, chunk)
                    sent_total_bytes += len(chunk)

                    if progress_callback and (sent_total_bytes % (CHUNK_SIZE * 4) == 0 or sent_total_bytes == total_file_size):
                        speed = (sent_total_bytes / (time.time() - upload_start + 0.001)) / (1024 * 1024)
                        upload_pct = (sent_total_bytes / (total_file_size or 1)) * 100.0
                        if is_concat:
                            status_text = f"Uploading part {i+1}/{len(input_files)}: {fname} ({format_bytes(sent_total_bytes)}/{format_bytes(total_file_size)}) @ {speed:.2f} MB/s"
                        else:
                            status_text = f"Uploading asset ({format_bytes(sent_total_bytes)}/{format_bytes(total_file_size)}) @ {speed:.2f} MB/s"
                        progress_callback({
                            "status": status_text,
                            "percent": upload_pct,
                            "upload_progress": upload_pct,
                            "current_part": i + 1,
                            "total_parts": len(input_files)
                        })

            send_packet(self.sock, MsgType.FILE_EOF, fhash.encode("utf-8"))

        upload_duration = time.time() - upload_start


        # 3. Stream Real-Time Progress from Worker
        remote_compute_start = time.time()
        result_payload = None

        while True:
            if cancel_check and cancel_check():
                send_json(self.sock, MsgType.CANCEL_REQ, {"task_id": task_id})
                raise InterruptedError("Job cancelled by user.")

            msg_type, payload = read_packet(self.sock)

            if msg_type == MsgType.PROGRESS:
                import json
                prog_data = json.loads(payload.decode("utf-8"))
                if progress_callback:
                    progress_callback(prog_data)

            elif msg_type == MsgType.JOB_RESULT:
                import json
                result_payload = json.loads(payload.decode("utf-8"))
                break

            elif msg_type == MsgType.ERROR:
                import json
                err_data = json.loads(payload.decode("utf-8"))
                raise RuntimeError(f"Remote Worker Execution Error: {err_data.get('error')}")

            else:
                pass

        remote_compute_duration = time.time() - remote_compute_start

        # 4. Download Rendered Output File with Checksum Validation
        out_filename = result_payload.get("output_file_name", f"output_{task_id}.mp4")
        expected_out_size = result_payload.get("output_size_bytes", 0)
        expected_out_sha256 = result_payload.get("output_sha256", "")
        download_start = time.time()

        os.makedirs(output_dir, exist_ok=True)
        local_output_path = os.path.join(output_dir, out_filename)

        if progress_callback:
            progress_callback({"status": "Downloading rendered asset from worker node...", "percent": 100.0})

        send_json(self.sock, MsgType.DOWNLOAD_REQ, {"task_id": task_id, "file_name": out_filename})

        # Read download acceptance
        msg_type, dl_ack = read_json(self.sock)
        recv_bytes = 0
        hasher = hashlib.sha256()

        with open(local_output_path, "wb") as f:
            while True:
                c_type, c_data = read_packet(self.sock)
                if c_type == MsgType.FILE_CHUNK:
                    f.write(c_data)
                    hasher.update(c_data)
                    recv_bytes += len(c_data)
                elif c_type == MsgType.FILE_EOF:
                    break

        download_duration = time.time() - download_start
        computed_out_sha256 = hasher.hexdigest()

        # Validate download integrity
        checksum_verified = (computed_out_sha256.lower() == expected_out_sha256.lower()) if expected_out_sha256 else True

        # 5. Download Server Execution Log File & Standardize logs.txt
        log_filename = result_payload.get("log_file_name", "")
        server_logs_text = result_payload.get("logs_text", "")
        local_log_path = ""

        if log_filename:
            local_log_path = os.path.join(output_dir, log_filename)
            try:
                if progress_callback:
                    progress_callback({"status": "Downloading server execution logs...", "percent": 100.0})
                send_json(self.sock, MsgType.DOWNLOAD_REQ, {"task_id": task_id, "file_name": log_filename})
                msg_type, log_ack = read_json(self.sock)
                if msg_type == MsgType.JOB_ACCEPTED:
                    with open(local_log_path, "wb") as f:
                        while True:
                            c_type, c_data = read_packet(self.sock)
                            if c_type == MsgType.FILE_CHUNK:
                                f.write(c_data)
                            elif c_type == MsgType.FILE_EOF:
                                break
                if not server_logs_text and os.path.exists(local_log_path):
                    with open(local_log_path, "r", encoding="utf-8", errors="ignore") as f:
                        server_logs_text = f.read()
            except Exception:
                # If downloading log file had any network issue, write text directly if available
                if server_logs_text:
                    try:
                        with open(local_log_path, "w", encoding="utf-8") as f:
                            f.write(server_logs_text)
                    except Exception:
                        pass
        elif server_logs_text:
            # Generate local log file if server provided text
            local_log_path = os.path.join(output_dir, f"out_{task_id}_render_log.txt")
            try:
                with open(local_log_path, "w", encoding="utf-8") as f:
                    f.write(server_logs_text)
            except Exception:
                pass

        # Always guarantee a standardized logs.txt file is saved in output_dir alongside the video
        standard_logs_file = os.path.join(output_dir, "logs.txt")
        try:
            if local_log_path and os.path.exists(local_log_path):
                if os.path.abspath(local_log_path) != os.path.abspath(standard_logs_file):
                    import shutil
                    shutil.copy2(local_log_path, standard_logs_file)
            elif server_logs_text:
                with open(standard_logs_file, "w", encoding="utf-8") as lf:
                    lf.write(server_logs_text)
            if os.path.exists(standard_logs_file):
                local_log_path = standard_logs_file
        except Exception:
            pass

        total_turnaround_time = upload_duration + remote_compute_duration + download_duration
        network_overhead_time = upload_duration + download_duration

        return {
            "success": True,
            "task_id": task_id,
            "is_concat": is_concat,
            "parts_count": len(input_files),
            "input_files": input_files,
            "engine": result_payload.get("engine", "Remote Worker"),
            "local_output_path": local_output_path,
            "local_log_path": local_log_path,
            "server_logs_text": server_logs_text,
            "input_file_size": total_file_size,
            "output_file_size": os.path.getsize(local_output_path),
            "upload_duration_sec": round(upload_duration, 3),
            "remote_compute_duration_sec": round(remote_compute_duration, 3),
            "download_duration_sec": round(download_duration, 3),
            "network_overhead_sec": round(network_overhead_time, 3),
            "total_turnaround_sec": round(total_turnaround_time, 3),
            "input_sha256": file_hashes[0] if not is_concat else ", ".join(h[:8] for h in file_hashes),
            "output_sha256": computed_out_sha256,
            "checksum_verified": checksum_verified
        }

    def offload_capcut_timeline(
        self,
        wire_plan: Dict[str, Any],
        media_files: list,
        output_dir: str,
        output_name: str,
        render_config: Dict[str, Any],
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None
    ) -> Dict[str, Any]:
        """
        CAPCUT EXPORT OFFLOAD: sends the CapCut render plan + the media files it uses to Computer B,
        B renders the timeline (NVENC / CPU), and the finished video is downloaded back here
        (SHA-256 verified) as <output_dir>/<output_name>.
        """
        import json
        import shutil
        media_files = [str(f) for f in media_files]
        for f in media_files:
            if not os.path.isfile(f):
                raise FileNotFoundError(f"Source media not found: {f}")

        task_id = f"cap_{uuid.uuid4().hex[:8]}"
        sizes, hashes = [], []
        for i, fp in enumerate(media_files):
            if progress_callback:
                progress_callback({"status": f"Computing SHA-256 for media {i+1}/{len(media_files)}...", "percent": 0.0})
            hashes.append(compute_sha256(fp))
            sizes.append(os.path.getsize(fp))
        total_size = sum(sizes)

        if not self.is_connected or not self.sock:
            self.connect()
            self.perform_handshake()

        cfg = dict(render_config)
        cfg["plan"] = wire_plan
        job_meta = {
            "task_id": task_id,
            "task_type": "capcut_timeline",
            "is_concat": False,
            "file_name": output_name,
            "file_size": total_size,
            "sha256": "",
            "files": [{"index": i, "file_name": os.path.basename(fp), "file_size": sizes[i], "sha256": hashes[i]}
                      for i, fp in enumerate(media_files)],
            "config": cfg
        }
        if progress_callback:
            progress_callback({"status": f"Sending CapCut project ({len(media_files)} media files) to Computer B...", "percent": 0.0})
        send_json(self.sock, MsgType.JOB_SUBMIT, job_meta)
        msg_type, ack = read_json(self.sock)
        if msg_type != MsgType.JOB_ACCEPTED:
            raise ConnectionError(f"Worker did not accept CapCut job: {ack}")

        # Upload all media
        upload_start = time.time()
        sent = 0
        for i, fp in enumerate(media_files):
            with open(fp, "rb") as f:
                while chunk := f.read(CHUNK_SIZE):
                    if cancel_check and cancel_check():
                        send_json(self.sock, MsgType.CANCEL_REQ, {"task_id": task_id})
                        self.disconnect()
                        raise InterruptedError("Export cancelled by user.")
                    send_packet(self.sock, MsgType.FILE_CHUNK, chunk)
                    sent += len(chunk)
                    if progress_callback and (sent % (CHUNK_SIZE * 8) < CHUNK_SIZE or sent == total_size):
                        speed = (sent / (time.time() - upload_start + 0.001)) / (1024 * 1024)
                        pct = sent / (total_size or 1) * 100.0
                        progress_callback({
                            "status": f"Uploading media {i+1}/{len(media_files)}: {os.path.basename(fp)} "
                                      f"({format_bytes(sent)}/{format_bytes(total_size)}) @ {speed:.1f} MB/s",
                            "percent": pct, "phase": "upload", "upload_progress": pct})
            send_packet(self.sock, MsgType.FILE_EOF, hashes[i].encode("utf-8"))
        upload_duration = time.time() - upload_start

        # Live progress from the remote render
        remote_start = time.time()
        result_payload = None
        while True:
            if cancel_check and cancel_check():
                send_json(self.sock, MsgType.CANCEL_REQ, {"task_id": task_id})
                self.disconnect()
                raise InterruptedError("Export cancelled by user.")
            msg_type, payload = read_packet(self.sock)
            if msg_type == MsgType.PROGRESS:
                prog = json.loads(payload.decode("utf-8"))
                prog["phase"] = "render"
                if progress_callback:
                    progress_callback(prog)
            elif msg_type == MsgType.JOB_RESULT:
                result_payload = json.loads(payload.decode("utf-8"))
                break
            elif msg_type == MsgType.ERROR:
                err = json.loads(payload.decode("utf-8"))
                raise RuntimeError(f"Computer B render error: {err.get('error')}")
        remote_duration = time.time() - remote_start

        # Download the rendered video
        out_remote = result_payload.get("output_file_name", f"out_{task_id}_capcut.mp4")
        expected_sha = result_payload.get("output_sha256", "")
        os.makedirs(output_dir, exist_ok=True)
        tmp_path = os.path.join(output_dir, f".{task_id}.part")
        final_path = os.path.join(output_dir, output_name)
        if progress_callback:
            progress_callback({"status": "Downloading rendered video from Computer B...", "percent": 100.0, "phase": "download"})
        dl_start = time.time()
        send_json(self.sock, MsgType.DOWNLOAD_REQ, {"task_id": task_id, "file_name": out_remote})
        msg_type, dl_ack = read_json(self.sock)
        if msg_type == MsgType.ERROR:
            raise RuntimeError(f"Download failed: {dl_ack.get('error')}")
        total_dl = dl_ack.get("file_size", 0)
        hasher = hashlib.sha256()
        got = 0
        with open(tmp_path, "wb") as f:
            while True:
                c_type, c_data = read_packet(self.sock)
                if c_type == MsgType.FILE_CHUNK:
                    f.write(c_data)
                    hasher.update(c_data)
                    got += len(c_data)
                    if progress_callback and total_dl and got % (CHUNK_SIZE * 16) < CHUNK_SIZE:
                        progress_callback({"status": f"Downloading rendered video ({format_bytes(got)}/{format_bytes(total_dl)})...",
                                           "percent": 100.0, "phase": "download"})
                elif c_type == MsgType.FILE_EOF:
                    break
        dl_duration = time.time() - dl_start
        verified = (hasher.hexdigest().lower() == expected_sha.lower()) if expected_sha else True
        if not verified:
            try:
                os.remove(tmp_path)
            except Exception:
                pass
            raise RuntimeError("SHA-256 mismatch on downloaded video - transfer corrupted, nothing was saved.")
        if os.path.exists(final_path):
            try:
                os.remove(final_path)
            except Exception:
                pass
        shutil.move(tmp_path, final_path)

        # Server render log
        log_text = result_payload.get("logs_text", "")
        log_path = ""
        if log_text:
            log_path = os.path.splitext(final_path)[0] + "_render_log.txt"
            try:
                with open(log_path, "w", encoding="utf-8") as lf:
                    lf.write(log_text)
            except Exception:
                log_path = ""

        return {
            "success": True,
            "task_id": task_id,
            "engine": result_payload.get("engine", "Remote Worker"),
            "local_output_path": final_path,
            "local_log_path": log_path,
            "warnings": result_payload.get("warnings", []),
            "input_file_size": total_size,
            "output_file_size": os.path.getsize(final_path),
            "upload_duration_sec": round(upload_duration, 3),
            "remote_compute_duration_sec": round(remote_duration, 3),
            "download_duration_sec": round(dl_duration, 3),
            "total_turnaround_sec": round(upload_duration + remote_duration + dl_duration, 3),
            "output_sha256": hasher.hexdigest(),
            "checksum_verified": verified
        }

    def offload_cuda_compute(
        self,
        matrix_size: int,
        iterations: int,
        output_dir: str,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None
    ) -> Dict[str, Any]:
        """Submits a parallel matrix tensor compute workload to remote worker."""
        task_id = f"cuda_{uuid.uuid4().hex[:8]}"
        job_meta = {
            "task_id": task_id,
            "task_type": "cuda_compute",
            "file_name": "",
            "file_size": 0,
            "sha256": "",
            "config": {"matrix_size": matrix_size, "iterations": iterations}
        }
        send_json(self.sock, MsgType.JOB_SUBMIT, job_meta)

        msg_type, ack = read_json(self.sock)
        if msg_type != MsgType.JOB_ACCEPTED:
            raise ConnectionError(f"Job rejected: {ack}")

        start_time = time.time()
        result_payload = None

        while True:
            msg_type, payload = read_packet(self.sock)
            if msg_type == MsgType.PROGRESS:
                import json
                prog_data = json.loads(payload.decode("utf-8"))
                if progress_callback:
                    progress_callback(prog_data)
            elif msg_type == MsgType.JOB_RESULT:
                import json
                result_payload = json.loads(payload.decode("utf-8"))
                break
            elif msg_type == MsgType.ERROR:
                import json
                err = json.loads(payload.decode("utf-8"))
                raise RuntimeError(err.get("error"))

        total_time = time.time() - start_time
        return {
            "success": True,
            "task_id": task_id,
            "total_turnaround_sec": round(total_time, 3),
            "result_payload": result_payload
        }

    def offload_custom_script(
        self,
        script_file: str,
        output_dir: str,
        config: Dict[str, Any],
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
        cancel_check: Optional[Callable[[], bool]] = None
    ) -> Dict[str, Any]:
        """
        Submits a custom Python project script or heavy computation to remote worker node.
        Uploads script, streams live execution stdout in real-time, downloads results.
        """
        if not os.path.exists(script_file):
            raise FileNotFoundError(f"Project script not found: {script_file}")

        file_size = os.path.getsize(script_file)
        task_id = f"proj_{uuid.uuid4().hex[:8]}"

        if progress_callback:
            progress_callback({"status": "Computing script checksum...", "percent": 0.0})
        script_sha256 = compute_sha256(script_file)

        if not self.is_connected or not self.sock:
            self.connect()
            self.perform_handshake()

        # 1. Submit Job Metadata
        job_meta = {
            "task_id": task_id,
            "task_type": "custom_script",
            "file_name": os.path.basename(script_file),
            "file_size": file_size,
            "sha256": script_sha256,
            "config": config
        }
        send_json(self.sock, MsgType.JOB_SUBMIT, job_meta)

        # 2. Wait for Acceptance
        msg_type, ack = read_json(self.sock)
        if msg_type != MsgType.JOB_ACCEPTED:
            raise ConnectionError(f"Worker rejected script job: {ack}")

        # 3. Stream Script to Worker
        upload_start = time.time()
        with open(script_file, "rb") as f:
            while chunk := f.read(CHUNK_SIZE):
                if cancel_check and cancel_check():
                    send_json(self.sock, MsgType.CANCEL_REQ, {"task_id": task_id})
                    raise InterruptedError("Job cancelled by user.")
                send_packet(self.sock, MsgType.FILE_CHUNK, chunk)

        send_packet(self.sock, MsgType.FILE_EOF, script_sha256.encode("utf-8"))
        upload_duration = time.time() - upload_start

        # 4. Stream Live Execution Output from Worker Node
        remote_compute_start = time.time()
        result_payload = None

        while True:
            if cancel_check and cancel_check():
                send_json(self.sock, MsgType.CANCEL_REQ, {"task_id": task_id})
                raise InterruptedError("Job cancelled by user.")

            msg_type, payload = read_packet(self.sock)

            if msg_type == MsgType.PROGRESS:
                import json
                prog_data = json.loads(payload.decode("utf-8"))
                if progress_callback:
                    progress_callback(prog_data)

            elif msg_type == MsgType.JOB_RESULT:
                import json
                result_payload = json.loads(payload.decode("utf-8"))
                break

            elif msg_type == MsgType.ERROR:
                import json
                err_data = json.loads(payload.decode("utf-8"))
                raise RuntimeError(f"Remote Worker Error: {err_data.get('error')}")

        remote_compute_duration = time.time() - remote_compute_start

        # 5. Download Output Summary from Worker
        out_filename = result_payload.get("output_file_name", f"out_{task_id}.json")
        expected_sha256 = result_payload.get("output_sha256", "")
        download_start = time.time()

        os.makedirs(output_dir, exist_ok=True)
        local_output_path = os.path.join(output_dir, out_filename)

        send_json(self.sock, MsgType.DOWNLOAD_REQ, {"task_id": task_id, "file_name": out_filename})
        msg_type, dl_ack = read_json(self.sock)

        hasher = hashlib.sha256()
        with open(local_output_path, "wb") as f:
            while True:
                c_type, c_data = read_packet(self.sock)
                if c_type == MsgType.FILE_CHUNK:
                    f.write(c_data)
                    hasher.update(c_data)
                elif c_type == MsgType.FILE_EOF:
                    break

        download_duration = time.time() - download_start
        computed_sha256 = hasher.hexdigest()
        checksum_verified = (computed_sha256.lower() == expected_sha256.lower()) if expected_sha256 else True
        total_time = upload_duration + remote_compute_duration + download_duration

        return {
            "success": True,
            "task_id": task_id,
            "engine": result_payload.get("engine", "Remote Worker Node"),
            "local_output_path": local_output_path,
            "upload_duration_sec": round(upload_duration, 3),
            "remote_compute_duration_sec": round(remote_compute_duration, 3),
            "download_duration_sec": round(download_duration, 3),
            "network_overhead_sec": round(upload_duration + download_duration, 3),
            "total_turnaround_sec": round(total_time, 3),
            "checksum_verified": checksum_verified,
            "result_payload": result_payload
        }

    def list_server_files(self) -> list:
        """Requests list of available files stored in Server's shared storage."""
        if not self.is_connected or not self.sock:
            self.connect()
            self.perform_handshake()

        send_json(self.sock, MsgType.FILE_LIST_REQ, {})
        msg_type, data = read_json(self.sock)
        if msg_type == MsgType.FILE_LIST_RESP:
            return data.get("files", [])
        return []

    def upload_shared_file(self, file_path: str, progress_callback: Optional[Callable[[str], None]] = None) -> bool:
        """Uploads a file directly to the Server's shared storage hub over LAN."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        if not self.is_connected or not self.sock:
            self.connect()
            self.perform_handshake()

        file_size = os.path.getsize(file_path)
        file_name = os.path.basename(file_path)
        sha256 = compute_sha256(file_path)

        send_json(self.sock, MsgType.FILE_SHARE_UP, {
            "file_name": file_name,
            "file_size": file_size,
            "sha256": sha256
        })

        msg_type, ack = read_json(self.sock)
        if msg_type != MsgType.FILE_SHARE_ACK:
            raise ConnectionError(f"Server rejected file upload: {ack}")

        sent_bytes = 0
        with open(file_path, "rb") as f:
            while chunk := f.read(CHUNK_SIZE):
                send_packet(self.sock, MsgType.FILE_CHUNK, chunk)
                sent_bytes += len(chunk)
                if progress_callback:
                    pct = (sent_bytes / file_size) * 100.0
                    progress_callback(f"Uploaded {format_bytes(sent_bytes)}/{format_bytes(file_size)} ({pct:.1f}%)")

        send_packet(self.sock, MsgType.FILE_EOF, sha256.encode("utf-8"))
        msg_type, final_ack = read_json(self.sock)
        return msg_type == MsgType.FILE_SHARE_ACK

    def download_shared_file(self, file_name: str, output_dir: str, progress_callback: Optional[Callable[[str], None]] = None) -> str:
        """Downloads a file from Server's shared storage hub to local directory."""
        if not self.is_connected or not self.sock:
            self.connect()
            self.perform_handshake()

        os.makedirs(output_dir, exist_ok=True)
        dest_path = os.path.join(output_dir, file_name)

        send_json(self.sock, MsgType.DOWNLOAD_REQ, {"file_name": file_name})
        msg_type, meta = read_json(self.sock)

        if msg_type == MsgType.ERROR:
            raise RuntimeError(meta.get("error", "Error downloading file from server"))

        total_size = meta.get("file_size", 0)
        expected_sha = meta.get("sha256", "")

        recv_bytes = 0
        hasher = hashlib.sha256()

        with open(dest_path, "wb") as f:
            while True:
                c_type, c_data = read_packet(self.sock)
                if c_type == MsgType.FILE_CHUNK:
                    f.write(c_data)
                    hasher.update(c_data)
                    recv_bytes += len(c_data)
                    if progress_callback and total_size > 0:
                        pct = (recv_bytes / total_size) * 100.0
                        progress_callback(f"Downloaded {format_bytes(recv_bytes)}/{format_bytes(total_size)} ({pct:.1f}%)")
                elif c_type == MsgType.FILE_EOF:
                    break

        return dest_path
