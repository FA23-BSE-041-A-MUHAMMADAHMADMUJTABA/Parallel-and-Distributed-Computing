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
Double-click **build_exe.bat** on a Windows PC with Python 3.10-3.12. It produces
`dist\GPUShare-Server.exe` and `dist\GPUShare-Client.exe` (single files, no Python needed on the target PCs).
Copy Server.exe to the GPU PC and Client.exe to the other PC. (Build on the GPU PC with the CUDA PyTorch line enabled, which is the default in the script.)
No Windows PC handy? Push this folder to GitHub and run the "Build Windows EXE" workflow, then download the artifact.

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
