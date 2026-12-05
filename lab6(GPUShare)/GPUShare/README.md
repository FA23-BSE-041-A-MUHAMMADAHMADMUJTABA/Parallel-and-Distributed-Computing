# GPUShare - LAN-based Remote AI Computing Platform
Parallel & Distributed Processing assignment. Two independent Python desktop apps that talk over a **direct Ethernet cable (no internet)**:

* **GPUShare Client** (dataset owner): pick a 100k-image dataset, choose a CNN, set parameters, send the job, watch live progress, get the trained model back.
* **GPUShare Server** (GPU computer): receives the job, trains on its GPU in the background (lower priority, so the user keeps working), streams progress, returns model + report.

UI design: Figma file "GPUShare - Client & Server UI/UX" (design system + 6 screens). The Qt stylesheet in `gpushare/common/theme.py` uses the exact same tokens.

## Tech stack
Python, PySide6 (desktop UI), FastAPI + uvicorn (server API), WebSocket (live updates), PyTorch + CUDA (CNN training), OpenCV (images), UDP broadcast (automatic LAN discovery).

## Quick start (from source)
```
pip install -r requirements.txt
python run_server.py      # on the GPU computer
python run_client.py      # on the dataset computer
```
## Windows .exe (one for each computer)
Double-click **build_exe.bat** on a Windows PC with Python 3.10-3.12. It builds in `--onedir` mode (`--noupx`) and produces:
* `dist\GPUShare-Server\GPUShare-Server.exe`
* `dist\GPUShare-Client\GPUShare-Client.exe`

Copy the **entire** `GPUShare-Server` folder to the GPU PC and the **entire** `GPUShare-Client` folder to the dataset PC (no Python needed on the target PCs).
> **Why `--onedir` instead of `--onefile`?** PyTorch + CUDA bundles are ~2.4 GB. `--onefile` extracts ~4–5 GB of DLLs (like `cublasLt64_12.dll`) into `%TEMP%` on `C:` on every launch, which fails with `decompression resulted in return code -1!` if `C:` is low on space. `--onedir` keeps DLLs pre-extracted in `_internal/` for instant startup and zero temp-space overhead.

No Windows PC handy? Push this folder to GitHub and run the "Build Windows EXE" workflow, then download the artifact.

## Documentation & Guides (Roman Urdu)
* [Concepts Guide (`../concept.txt`)](../concept.txt) — Distributed GPU offloading, UDP discovery, FastAPI/WebSocket, Job Queue, CPU vs CUDA GPU parallelism.
* [Detailed Code Working (`../working.txt`)](../working.txt) — Module-by-module code walkthrough, API endpoints, and `.exe` troubleshooting.
* [Lab Report (`../GPUShare_Report.docx`)](../GPUShare_Report.docx)

## Screenshots

### Server
* [Server Dashboard](./ss/server%20dashboard.PNG) · [Server Queue](./ss/server%20queue.PNG) · [Server Activity](./ss/server%20activity.PNG)

<p align="center">
  <img src="./ss/server%20dashboard.PNG" alt="GPUShare Server Dashboard" width="420"/>
  &nbsp;&nbsp;
  <img src="./ss/server%20queue.PNG" alt="GPUShare Server Queue" width="420"/>
</p>
<p align="center">
  <img src="./ss/server%20activity.PNG" alt="GPUShare Server Activity" width="420"/>
</p>

### Client
* [Client Dashboard](./ss/client%20dashboard.PNG) · [Client Job](./ss/client%20job.PNG) · [Client Monitor](./ss/client%20monitor.PNG) · [Client Results](./ss/client%20results.PNG)

<p align="center">
  <img src="./ss/client%20dashboard.PNG" alt="GPUShare Client Dashboard" width="420"/>
  &nbsp;&nbsp;
  <img src="./ss/client%20job.PNG" alt="GPUShare Client Job Setup" width="420"/>
</p>
<p align="center">
  <img src="./ss/client%20monitor.PNG" alt="GPUShare Client Live Monitor" width="420"/>
  &nbsp;&nbsp;
  <img src="./ss/client%20results.PNG" alt="GPUShare Client Results & Speedup" width="420"/>
</p>

## Connect the two computers (direct cable)
1. Plug one Ethernet cable between both PCs. Windows gives each a 169.254.x.x address after ~30 seconds, which is enough. (Optional fixed IPs: `set_direct_lan_ip.bat`.)
2. On the Server PC run `allow_firewall.bat` once as Administrator (or click "Allow" when Windows asks).
3. Start the Server, then the Client. The server appears in the Client automatically; click it. If not, type the address shown on the Server dashboard.

## Dataset format
One sub-folder per class: `dataset/cats/*.jpg`, `dataset/dogs/*.jpg`, ... (JPG/PNG).
No dataset? Click **Create sample (100k)** in the Client to generate a 100,000-image 10-class set for testing.

## Workflow
Start Client -> select dataset -> choose model/parameters -> Send Training Request -> server unpacks, loads to GPU memory, trains, streams loss/accuracy/throughput -> client downloads `model.pt` + `report.json` (saved in `~/GPUShare/Results/`).

## Suggested experiments (all supported)
| Experiment | How |
|---|---|
| CPU training on client | Run on = "CPU on this PC" |
| CPU training on server | Run on = "CPU on server" |
| GPU training on server | Run on = "GPU on server" |
| Remote GPU from client | Same, via the cable |
| Performance comparison | Results page: bars + speed-up, history table |
| Network transfer speed | Shown during upload and on the Results page (MB/s) |

## Bonus features included
Job queue with multiple clients (server runs one job at a time, others wait), pause / resume / cancel, detailed performance report (`report.json`), experiment history.

## Project layout
```
gpushare/common   theme, widgets, shell, LAN discovery, constants
gpushare/core     dataset loading, 3 CNN models, training loop (CPU/GPU, AMP)
gpushare/server   FastAPI app, job queue/worker, desktop GUI
gpushare/client   API client, dataset packer + sample generator, job runner, desktop GUI
```
## API (server)
`GET /api/info` · `POST /api/jobs` · `PUT /api/jobs/{id}/dataset` · `POST /api/jobs/{id}/start|pause|resume|cancel` · `GET /api/jobs/{id}/model|report` · `WS /ws/jobs/{id}`
