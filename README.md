# 🚀 Parallel and Distributed Computing (CSC-334)

<p align="center">
  <img src="https://img.shields.io/badge/Course-CSC--334%20Parallel%20%26%20Distributed%20Computing-blue?style=for-the-badge&logo=codeforces" alt="Course Badge"/>
  <img src="https://img.shields.io/badge/Language-Python%203.x-yellow?style=for-the-badge&logo=python" alt="Python Badge"/>
  <img src="https://img.shields.io/badge/Networking-TCP%20%2F%20IP%20Sockets-brightgreen?style=for-the-badge&logo=wireshark" alt="Sockets Badge"/>
  <img src="https://img.shields.io/badge/Concurrency-Multi--Threading-orange?style=for-the-badge&logo=speedtest" alt="Concurrency Badge"/>
</p>

---

## 👨‍💻 Student Profile

| Field | Details |
| :--- | :--- |
| **Student Name** | **Muhammad Ahmad Mujtaba** |
| **Registration No** | **FA23-BSE-041** |
| **Class & Section** | **BSE 7A (Software Engineering)** |
| **Department** | **Computer Science & Software Engineering** |
| **Course Title** | **Parallel and Distributed Computing (CSC-334)** |
| **Instructor / Lab Manual** | SP24 Version 2.0 |

---

## 📖 Repository Overview

This repository contains the practical laboratory implementations, conceptual guides, and execution traces for **Parallel and Distributed Computing (CSC-334)**. The labs focus on low-level network communication, socket architecture, concurrent programming, and synchronization mechanisms using Python.

---

## 🗂️ Lab Modules & Index

| Lab | Title & Focus | Key Concepts & Techniques | Directory | Status |
| :---: | :--- | :--- | :---: | :---: |
| **Lab 02** | **Socket Programming: Variable-Length Framing** | • TCP Byte-Stream Nature<br>• Head-of-Line Blocking Solution<br>• Length-Prefix Framing (`zfill(3)`)<br>• Custom `recvall()` implementation | [📂 `lab2/`](./lab2/) | ✅ Completed |
| **Lab 03** | **Multi-Threaded TCP Server & Client** | • Multi-Threading via `threading.Thread`<br>• Simultaneous Multi-Client Handling<br>• Thread Synchronization (`threading.Lock`)<br>• Explicit `acquire()` & `release()`<br>• Real-time Thread/IP/Port Terminal Output | [📂 `lab3/`](./lab3/) | ✅ Completed |
| **Lab 04** | **Custom Distributed Task Offloading & Remote GPU Rendering** | • Peer-to-Peer LAN / Wi-Fi Offloading<br>• Binary+JSON Socket Protocol & Ping Check<br>• FFmpeg NVENC (GPU) & Multi-Part Concat Engine<br>• Dual `CTkScrollableFrame` Desktop Client GUI<br>• Real-Time Progress Streaming & Per-Part SHA-256<br>• Windows Playback Guarantee (`yuv420p` + `faststart`)<br>• Empirical Benchmarking, Speedup & Overhead Analysis | [📂 `lab4/`](./lab4/) | ✅ Completed (100/100) |
| **Lab 05** | **Bluetooth Offline Distributed Multiplayer Ludo Studio** | • Universal Single-File Python Architecture (`ludo.py`)<br>• 100% Vector Canvas 2D Board & SVG 3D Obsidian Dice<br>• Offline P2P via Bluetooth Tethering / Mobile Hotspot<br>• Desk Management (4-Digit Corner Code, Strict Manual Start)<br>• Real Scannable High-Res QR Code & Auto-Fill Link<br>• 100% Authentic 15x15 Rules Engine (56 Steps, Captures, Kills) | [📂 `Lab5(ludo with bluetooth)/`](./Lab5(ludo%20with%20bluetooth)/) | ✅ Completed |
| **Lab 06** | **GPUShare: LAN-Based Remote AI Computing Platform** | • Client-Server Distributed CNN Training over Direct LAN<br>• UDP Broadcast Auto-Discovery (`8766`) & FastAPI + WebSocket (`8765`)<br>• Thread-Safe `queue.Queue()` Job Manager (Pause/Resume/Cancel)<br>• PyTorch CUDA GPU vs CPU Speedup & `ThreadPoolExecutor` Loader<br>• PySide6 Desktop UI & `--onedir` Windows `.exe` Packaging | [📂 `lab6(GPUShare)/`](./lab6(GPUShare)/) | ✅ Completed |
| **Lab 07** | **LANShare: Socket-Based LAN File & Folder Transfer** | • Dual-Mode (Send + Receive) Single App over Direct Ethernet<br>• UDP Broadcast Receiver Discovery (`8781`) & APIPA (`169.254.x.x`)<br>• 4-Byte Length-Prefixed JSON Framing (`struct.pack("!I", ...)`)<br>• 1 MB Chunked TCP Streaming (`TCP_NODELAY`, `SO_SNDBUF = 4 MB`)<br>• Per-File CRC32 Checksum, Path Sanitization & Auto-Unzip | [📂 `lab7(file-sharing)/`](./lab7(file-sharing)/) | ✅ Completed |

---

## 🔬 Lab Highlights

### 🔹 [Lab 02: Variable Length Message Framing](./lab2/)
- **Problem**: Solved the default 16-character fixed-length buffer limitation in naive TCP sockets.
- **Framing Protocol**: Implemented a 3-digit length prefix header using `.zfill(3)` allowing payload sizes up to 255 bytes.
- **Reliable Reception**: Engineered a `recvall()` function to guarantee exact byte reception across variable chunk arrivals.

### 🔹 [Lab 03: Multi-Threaded TCP Server with Synchronization](./lab3/)
- **Architecture**: Decoupled the **Main Listener Thread** from connection handling by dynamically spawning a dedicated **Worker Thread** for each incoming client.
- **Synchronization & Mutex**: Utilized `threading.Lock()` with explicit `.acquire()` and `.release()` in `safe_print()` and state management routines to eliminate race conditions.
- **Continuous Two-Way Exchange**: Enabled persistent, interactive duplex communication with graceful shutdown upon receiving termination signals (`exit`/`quit`).
- **Live Output Trace & Verification**: Complete terminal output screenshots included demonstrating concurrent multi-client sessions.

### 🔹 [Lab 04: Custom Distributed Task Offloading & Remote GPU Rendering](./lab4/)
- **Task 1: Networking & Handshake Setup (20 Marks)**: Peer-to-peer static IP configuration (`192.168.1.1` server, `192.168.1.2` client), framed handshake protocol (`MAGIC = b"DC"`), server capability discovery (CPU/GPU/NVENC), and real-time RTT latency ping probe.
- **Task 2: Remote GPU Execution Engine Daemon & Multi-Part Concat (25 Marks)**: Background worker daemon executing FFmpeg NVENC hardware acceleration (`-c:v h264_nvenc`) with intelligent CPU multi-threading fallback (`libx264`), server-side Concat Demuxer for stitching sequential video parts, CUDA / NumPy parallel matrix tensor compute workloads, and 100% Windows playback compatibility (`yuv420p` + `-movflags +faststart`).
- **Task 3: Client Desktop GUI Application & Responsive Scrollable Interface (25 Marks)**: Modern CustomTkinter dark-mode desktop interface featuring dual `CTkScrollableFrame` columns, 4 video selection workflows (`📁 Select Entire Folder`, `📑 Select Multiple Files`, `📄 Single File`, and custom index range `1-4`), live Workload Queue Card with natural alphanumeric sorting (`part1`, `part2`, ..., `part10`), and single consolidated output (`combined_video.mp4`).
- **Task 4: Real-Time Progress Tracking & Network Robustness (15 Marks)**: Real-time asynchronous streaming of transcode progress (percentage, FPS, speed multiplier, ETA), 64KB chunked sequential multi-part file streaming, and end-to-end per-part SHA-256 cryptographic checksum integrity verification.
- **Task 5: Performance Benchmarking & Analysis Report (15 Marks)**: Automated comparative suite measuring local vs remote offloading across 480p, 720p, and 1080p, computing speedup factors ($S > 5.2\times$), network overhead ($\eta_{net} \approx 26.8\%$), and generating publication-quality analytical plots.

#### 🎬 Lab 04 Live Execution Demonstration
<p align="center">
  <img src="./lab4/ss/demo.gif" alt="Lab 04 Live Execution Demo" width="850"/>
</p>
<p align="center">
  <i>Real-Time Distributed Task Offloading: Handshake, Asset Upload, Progress Streaming, Remote Transcoding, Download & SHA-256 Verification (<a href="./lab4/ss/demo.mp4">Watch Full HD Video</a>)</i>
</p>

### 🔹 [Lab 05: Bluetooth Offline Distributed Multiplayer Ludo Studio](./Lab5(ludo%20with%20bluetooth)/)
- **Universal Single-File Architecture (`ludo.py`)**: Built entirely with Python's standard library (`http.server`, `socket`, `threading`, `json`). Zero external packages (`pip`) and zero external image asset files are required.
- **100% Vector Canvas & 3D SVG Dice**:
  - Replaces external JPEG/PNG dependencies with an interactive procedural 600x600 HTML5 Canvas 2D board faithfully replicating authentic Ludo geometry (`bg.jpg`): 4 corner yards with 4x4 rounded cards and concentric base discs (`[2, 2], [4, 2], [2, 4], [4, 4]`), 5-step colored home corridors, start squares with directional arrows, 4 quadrant-colored safe star cells, and clean central goal triangles.
  - Features an obsidian 3D vector SVG dice generator (`getDiceSvg`) with specular lighting bevels, radial gradient white pips, 360-degree tumbling animation, and active turn pulsing glow.
- **Distributed State Synchronization & Desk Lobby**:
  - Thread-safe desk management (`threading.Lock`) supporting unique 4-digit desk codes, permanent top-right corner desk badges, dynamic scannable QR codes encoding local network IPs, and a strict Leader-only manual start policy (never auto-starts).
  - High-frequency RESTful client polling (`450ms`) maintaining real-time board state, active turns, and action streams across all connected nodes.
- **Offline Bluetooth & Hotspot Networking**: Seamless peer-to-peer distributed gameplay between Computers, Laptops, Android, and iOS devices over pure **Bluetooth PAN (Personal Area Network)** or offline **Mobile Hotspot** with zero internet connection.
- **Authentic Rules Engine**: Full 56-step tracks, 4 player paths, safe squares, 3 consecutive sixes forfeiture, blockade mechanics, token captures, and bonus rolls.

#### 🎮 Lab 05 Cross-Platform Execution Previews
<p align="center">
  <img src="./Lab5(ludo with bluetooth)/ss/laptop.PNG" alt="Computer Laptop In-Game Board" width="850"/>
</p>
<p align="center">
  <i>Laptop & Desktop Gameplay: 15x15 Vector Canvas Board, 3D Obsidian Dice, Specular Tokens & Live HUD</i>
</p>

<p align="center">
  <img src="./Lab5(ludo with bluetooth)/ss/home.PNG" alt="Welcome Screen & Desk Launcher" width="420"/>
  &nbsp;&nbsp;
  <img src="./Lab5(ludo with bluetooth)/ss/qr%20code%20for%20joning.PNG" alt="Desk Lobby with QR Code" width="420"/>
</p>
<p align="center">
  <i>Left: Desk Creation & Joining Screen • Right: Desk Lobby with Corner Code & Real Scannable QR Pairing</i>
</p>

<p align="center">
  <img src="./Lab5(ludo with bluetooth)/ss/mobile.jpeg" alt="Mobile Touch Screen Play" width="340"/>
</p>
<p align="center">
  <i>Mobile Smartphone View: Touch-Optimized Responsive Gameplay via Bluetooth Tethering (Zero-Install)</i>
</p>

### 🔹 [Lab 06: GPUShare — LAN-Based Remote AI Computing Platform](./lab6(GPUShare)/)
- **Distributed Client-Server Architecture**: Separates the **Dataset Owner (Client)** from the **GPU Compute Node (Server)** over a direct Ethernet cable (`169.254.x.x` or static LAN IP) with zero internet required.
- **Auto-Discovery & Real-Time Streaming**: Uses UDP Broadcast (`8766`) for plug-and-play server discovery, FastAPI (`8765`) for streaming ZIP dataset uploads and model downloads (`model.pt`, `report.json`), and WebSockets (`WS /ws/jobs/{id}`) for live loss/accuracy metrics.
- **Concurrency & Parallelism**: Implements a thread-safe `queue.Queue()` job scheduler with `threading.Event` pause/resume/cancel controls, `ThreadPoolExecutor` parallel image decoding, and PyTorch CUDA GPU training (`SimpleCNN`, `ResNet-Mini`, `VGG-Mini`) vs CPU baseline comparison.
- **Windows `.exe` Packaging (`--onedir`)**: Packaged into `dist/GPUShare-Server/GPUShare-Server.exe` and `dist/GPUShare-Client/GPUShare-Client.exe` using PyInstaller `--onedir --noupx` so large PyTorch/CUDA DLLs (`cublasLt64_12.dll`, etc.) run directly without C:\Temp extraction failures.
- **Roman Urdu Guides**: Includes [concept.txt](./lab6(GPUShare)/concept.txt) and [working.txt](./lab6(GPUShare)/working.txt).

#### 🖥️ Lab 06 Execution Previews (Server & Client)
<p align="center">
  <img src="./lab6(GPUShare)/GPUShare/ss/server%20dashboard.PNG" alt="GPUShare Server Dashboard" width="420"/>
  &nbsp;&nbsp;
  <img src="./lab6(GPUShare)/GPUShare/ss/client%20dashboard.PNG" alt="GPUShare Client Dashboard" width="420"/>
</p>
<p align="center">
  <img src="./lab6(GPUShare)/GPUShare/ss/client%20monitor.PNG" alt="GPUShare Client Live Monitor" width="420"/>
  &nbsp;&nbsp;
  <img src="./lab6(GPUShare)/GPUShare/ss/client%20results.PNG" alt="GPUShare Client Results" width="420"/>
</p>
<p align="center">
  <i>Top: Server & Client Dashboards • Bottom: Live WebSocket Training Monitor & CPU vs GPU Speedup Results</i>
</p>

### 🔹 [Lab 07: LANShare — LAN-Based File & Folder Transfer Software](./lab7(file-sharing)/)
- **Unified Dual-Mode App**: Single PySide6 desktop app (`LANShare.exe`) with both **Send** and **Receive** modes running simultaneously.
- **Custom Binary+JSON Socket Protocol**: Uses 4-byte Big-Endian length-prefixed JSON framing over TCP (`8780`) with `TCP_NODELAY`, `SO_SNDBUF = 4 MB`, and 1 MB streaming chunks.
- **Reliability & Security**: Automatic UDP Broadcast discovery (`8781`), per-file `zlib.crc32` integrity verification, disk-space pre-checks, path traversal sanitization, name-clash auto-renaming (`(1)`), and optional ZIP-and-auto-unzip for nested folders.
- **Roman Urdu Guides**: Includes [concept.txt](./lab7(file-sharing)/concept.txt) and [working.txt](./lab7(file-sharing)/working.txt).

#### 📁 Lab 07 Execution Previews (Send, Receive & History)
<p align="center">
  <img src="./lab7(file-sharing)/LANShare/ss/sending.PNG" alt="LANShare Sending" width="420"/>
  &nbsp;&nbsp;
  <img src="./lab7(file-sharing)/LANShare/ss/reciveing.PNG" alt="LANShare Receiving" width="420"/>
</p>
<p align="center">
  <img src="./lab7(file-sharing)/LANShare/ss/history.PNG" alt="LANShare History" width="420"/>
</p>
<p align="center">
  <i>Direct Ethernet LAN Transfer: Sending Mode, Auto-Receiving Mode & Transfer History</i>
</p>

---

## 📂 Project Directory Structure

```text
Parallel-and-Distributed-Computing/
│
├── CSC-334_ P&DC_Lab manual_SP24_V2.0.pdf   # Official Course Lab Manual
├── README.md                                # Root Repository Documentation
│
├── lab2/                                    # Lab 02: Socket Variable-Length Framing
│   ├── TCPserver.py                         # Length-Prefix Frame Receiver Server
│   ├── TCPclient.py                         # Length-Padded Message Sender Client
│   ├── task1_client_length_padding.py       # Task 1 sub-module
│   ├── task2_client_prep_msg.py             # Task 2 sub-module
│   ├── task3_client_send.py                 # Task 3 sub-module
│   ├── task4_server_receive.py              # Task 4 sub-module
│   ├── concept_and_working.txt              # In-depth Roman Urdu & English Guide
│   ├── screenshot_server_output.png         # Terminal Output Screenshot
│   └── screenshot_client_output.png         # Terminal Output Screenshot
│
├── lab3/                                    # Lab 03: Multi-Threaded Socket Server
│   ├── server.py                            # Multi-Threaded TCP Server with Locks
│   ├── client.py                            # Interactive Continuous TCP Client
│   ├── concept.txt                          # Concise Concepts Guide (Roman Urdu)
│   ├── working.txt                          # Line-by-Line Code & Architecture Guide
│   ├── ss/                                  # Output Terminal Screenshots
│   │   ├── server.PNG                       # Server Multi-Client Terminal Log
│   │   ├── client1.PNG                      # Client 1 Interactive Session
│   │   └── client2.PNG                      # Client 2 Concurrent Session
│   └── README.md                            # Lab 03 Detailed Report & Screenshots
│
└── lab4/                                    # Lab 04: Custom Distributed Task Offloading & Remote GPU Rendering (100 Marks)
    ├── README.md                            # Lab 04 Master Documentation & Architecture Guide
    ├── concept.txt                          # Concise Concepts & Architecture Guide (Roman Urdu & English)
    ├── working.txt                          # Line-by-Line Code & Module Working Guide
    ├── requirements.txt                     # Dependencies (customtkinter, opencv, matplotlib, imageio-ffmpeg)
    ├── run_client.bat                       # 1-Click Client Launcher (Computer A)
    ├── run_server.bat                       # 1-Click Server Launcher (Computer B)
    ├── client/                              # Client Desktop Application Subsystem
    │   ├── client_gui.py                    # CustomTkinter Scrollable GUI (Folder / Multi-File Concat & Offload)
    │   ├── network_client.py                # Client Socket Layer, Handshake, Streamer & Checksum
    │   ├── benchmark.py                     # Local vs Remote Performance Benchmarking Suite
    │   ├── create_sample_parts.py           # Multi-Part Labeled Test Video Generator (Part 1, 2, 3)
    │   ├── sample_assets/                   # Test Video Assets (sample_parts/part1, part2, part3)
    │   └── client_downloads/                # Received Outputs (combined_video.mp4 & Server Logs)
    ├── server/                              # Server Worker Daemon Subsystem
    │   ├── server_gui.py                    # CustomTkinter Server Monitor & Node Dashboard
    │   ├── server_daemon.py                 # Remote Worker Daemon Entrypoint (0.0.0.0:5000)
    │   ├── network_server.py                # Multi-Threaded Socket Listener & Progress Streamer
    │   ├── execution_engine.py              # FFmpeg NVENC GPU & Multi-Part Concat Demuxer Engine
    │   └── task_queue.py                    # Thread-Safe Task Queue Manager
    ├── common/                              # Shared Protocol & Network Utilities
    │   ├── protocol.py                      # Framed Binary+JSON Protocol (Magic Bytes 'DC')
    │   └── utils.py                         # SHA-256 Hasher, System Capability Prober & Video Gen
    ├── config/                              # Network Topology & Guides
    │   ├── network_config.json              # Static IP & Buffer Specifications
    │   └── static_ip_guide.md               # Peer-to-Peer LAN / Wi-Fi Configuration Guide
    ├── ss/                                  # Live Execution Screenshots & Real Demo Recordings
    │   ├── demo.mp4                         # Full High-Definition Live System Execution Video
    │   ├── demo.gif                         # Animated Live Demonstration Preview GIF
    │   ├── client_gui_initial.PNG           # Client GUI Launch Window (Disconnected)
    │   ├── client_gui_handshake.PNG         # Worker Online, Latency Ping & Spec Discovery
    │   ├── client_gui_progress.PNG          # Real-Time Progress Streaming (FPS, Speed & ETA)
    │   ├── client_gui_completed.PNG         # Finished Offload & SHA-256 Verified Badge
    │   └── server_terminal_execution.PNG    # Remote Server Daemon Terminal Execution Trace
│   └── benchmarks/                          # Benchmarking Data & Visual Analysis
│       ├── benchmark_report.md              # Formal Technical Performance Analysis Report
│       ├── generate_benchmark_plots.py      # Matplotlib Analytical Chart Generator
│       ├── benchmark_data.json              # Empirical Benchmarking Records
│       ├── benchmark_execution_time.png     # Chart 1: Turnaround Time Comparison
│       └── benchmark_speedup_overhead.png   # Chart 2: Speedup vs Network Overhead
│
├── run_lab5.bat                             # One-Click Root Launcher for Lab 5
├── ludo.py                                  # Root Launcher Entrypoint for Lab 5
├── Lab5(ludo with bluetooth)/               # Lab 05: Bluetooth Offline Multiplayer Ludo Studio
│   ├── ludo.py                              # ALL-IN-ONE Universal Python Single-File Studio
│   ├── run_ludo.bat                         # One-Click Local Launcher
│   ├── ludo_logic.py                        # Standalone Authentic 15x15 Rules Engine
│   ├── bluetooth_network.py                 # Bluetooth RFCOMM / Sockets Transport
│   ├── ss/                                  # Live Execution Screenshots
│   │   ├── home.PNG                         # Welcome Screen & Desk Launcher
│   │   ├── qr code for joning.PNG           # Desk Lobby & Scannable QR Pairing
│   │   ├── laptop.PNG                       # Laptop / Desktop Active Match Board
│   │   └── mobile.jpeg                      # Mobile Responsive Smartphone View
│   └── README.md                            # Lab 05 Complete Documentation & Pairing Guide
│
├── lab6(GPUShare)/                          # Lab 06: GPUShare (LAN Remote GPU AI Training)
│   ├── concept.txt                          # Core Concepts Guide (Roman Urdu & English)
│   ├── working.txt                          # Detailed Code & EXE Working Guide (Roman Urdu)
│   ├── GPUShare_Report.docx                 # Formal Lab Report
│   └── GPUShare/
│       ├── run_server.py                    # Server Entrypoint (FastAPI + PySide6 + CUDA)
│       ├── run_client.py                    # Client Entrypoint (Dataset Upload & Live Charts)
│       ├── build_exe.bat                    # PyInstaller --onedir Windows EXE Builder
│       ├── allow_firewall.bat               # Windows Firewall Rule (TCP 8765, UDP 8766)
│       ├── set_direct_lan_ip.bat            # Optional Static IP Helper
│       ├── gpushare/                        # Core Modules (common, core, server, client)
│       ├── ss/                              # Server & Client Screenshots (dashboard, job, monitor, results, queue, activity)
│       └── README.md                        # GPUShare Setup & Usage Guide
│
└── lab7(file-sharing)/                      # Lab 07: LANShare (Direct LAN File & Folder Transfer)
    ├── concept.txt                          # Core Concepts Guide (Roman Urdu & English)
    ├── working.txt                          # Detailed Code Working Guide (Roman Urdu)
    ├── LANShare_Report.docx                 # Formal Lab Report
    └── LANShare/
        ├── run_lanshare.py                  # Unified Send/Receive Entrypoint
        ├── build_exe.bat                    # PyInstaller Windows EXE Builder
        ├── allow_firewall.bat               # Windows Firewall Rule (TCP 8780, UDP 8781)
        ├── set_direct_lan_ip.bat            # Optional Static IP Helper
        ├── lanshare/                        # Engine (transfer, protocol, netutil, main, history)
        ├── ss/                              # Sending, Receiving & History Screenshots
        └── README.md                        # LANShare Setup & Usage Guide
```

---

## ⚙️ Quick Start & Execution

### Prerequisites
- Python 3.8+ installed ([python.org](https://www.python.org/))
- For Lab 04 dependencies:
  ```bash
  pip install -r lab4/requirements.txt
  ```

---

### 1. Running Lab 05 (Bluetooth Offline Multiplayer Ludo Studio)

#### Option A: One-Click Launcher (Windows)
Double-click `run_lab5.bat` in the root directory, or execute:
```bash
python "Lab5(ludo with bluetooth)/ludo.py"
```

#### Option B: Cross-Device Offline Play
1. **Host Computer / Laptop**: Automatically launches `http://localhost:8080`. Click **"Create New Desk"** to generate a 4-digit Desk Code.
2. **Mobile Phones & Other Laptops**:
   - Connect via **Bluetooth Tethering** or **Offline Mobile Hotspot** (Zero internet / mobile data required).
   - Scan the on-screen high-res QR code with your phone camera, or visit `http://<Host-IP>:8080`.
   - The Desk Code auto-fills; click **"Join Desk"** and wait in the Lobby.
3. **Leader Control**: Once 2 or more players join, the Leader clicks **"START MATCH"** to begin!

---

### 2. Running Lab 04 (Distributed Task Offloading & Remote GPU Rendering)

#### Step A: Launch the Remote Worker Daemon (Server Node)
```bash
python lab4/server/server_daemon.py --host 0.0.0.0 --port 5000
```

#### Step B: Launch the Client Desktop GUI (Client Laptop)
```bash
python lab4/client/client_gui.py
```
- Click **"⚡ Handshake & Ping"** to verify connection and inspect remote hardware specs.
- Choose your video workload:
  - **📁 Select Entire Folder**: Combines all clips in a folder (e.g. `client/sample_assets/sample_parts/`).
  - **📑 Select Multiple Files**: Pick multiple video files from anywhere on disk to stitch into a master video.
  - **📄 Single File**: Offload a single video for hardware transcoding.
- Scroll down the left column using mouse wheel / scrollbar to inspect the live **Workload Queue Card**.
- Click **"🚀 Combine & Render Videos on Server (Computer B)"**.
- Once complete, click **"▶️ Play Video"** to watch the finished `combined_video.mp4` in Windows Media Player!

---

### 3. Running Lab 03 (Multi-Threaded Server & Concurrent Clients)
1. **Start the Multi-Threaded Server:**
   ```bash
   cd lab3
   python server.py
   ```
2. **Launch First Client (Terminal 2):**
   ```bash
   cd lab3
   python client.py
   ```
3. **Launch Second Client (Terminal 3):**
   ```bash
   cd lab3
   python client.py
   ```

### 4. Running Lab 06 (GPUShare — Remote GPU AI Training)
```bash
cd "lab6(GPUShare)/GPUShare"
python run_server.py      # On the NVIDIA GPU computer
python run_client.py      # On the dataset computer
```
Or run the pre-built Windows executables in `dist/GPUShare-Server/GPUShare-Server.exe` and `dist/GPUShare-Client/GPUShare-Client.exe`.

### 5. Running Lab 07 (LANShare — Direct LAN File Sharing)
```bash
cd "lab7(file-sharing)/LANShare"
python run_lanshare.py    # Run on both computers (Send & Receive modes)
```
Or run `dist/LANShare.exe` on both computers.

---

## 🛠️ Technologies & Concepts

- **Programming Language:** Python 3.13
- **Network Protocol:** TCP/IP (`SOCK_STREAM`), UDP Broadcast Discovery, Custom Length-Prefixed Binary+JSON Framing, FastAPI REST & WebSockets
- **Concurrency Model:** Multi-Threading (`threading.Thread`), `ThreadPoolExecutor`, Thread-Safe Queues (`queue.Queue`)
- **Synchronization Primitives:** Mutex Locks (`threading.Lock`, `.acquire()`, `.release()`), `threading.Event`
- **GPU Acceleration:** PyTorch + CUDA (`SimpleCNN`, `ResNet-Mini`, `VGG-Mini`), FFmpeg NVENC (`h264_nvenc`), High-Performance Parallel BLAS Matrix Compute
- **Integrity Validation:** SHA-256 & CRC32 (`zlib.crc32`) End-to-End Checksums
- **Desktop GUIs:** PySide6 (Qt6) & CustomTkinter (Modern Dark-Mode Desktop GUIs)
- **Benchmarking & Visualization:** Matplotlib, NumPy, Empirical Amdahl Scaling Analysis
- **Operating Systems:** Windows / POSIX Compliant Sockets

---

## 👥 Instructor Collaborator Requirement
As required by the assignment guidelines, the following instructor email account has been added as a collaborator:
- **Collaborator:** `githubprojectmin@gmail.com`

---

<p align="center">
  <i>Developed for CSC-334: Parallel and Distributed Computing • Department of Computer Science & Software Engineering</i>
</p>