# CapCut Export → Computer B  +  1-click EXE guide (CSC-334 Lab 4)

## 1. EXE kaise banayen (sirf EK baar, kisi bhi Windows PC par jahan Python 3.10+ ho)
1. Poora `lab4` folder khol kar **`build_exe.bat`** double-click karein (internet chahiye, ~5-10 min).
2. `release\` folder mein 2 exe milengi:
   - `CapCutOffload_Client.exe` → **Computer A** par copy karein
   - `CapCutOffload_Server.exe` → **Computer B** par copy karein
3. Un PCs par Python / koi install ki zaroorat nahi. ffmpeg exe ke andar hi hai.
   (Alternative: GitHub par push karein → Actions → "Build Windows EXEs" → artifact download.)

## 2. Roz ka use (kuch set nahi karna)
- **Computer B:** `CapCutOffload_Server.exe` → admin prompt par "Yes" → server khud listening shuru kar deta hai.
- **Computer A:** `CapCutOffload_Client.exe` → admin prompt par "Yes" → B khud dhoondh leta hai (~90 sec tak koshish karta rehta hai).
- **LAN cable ka IP + firewall ab automatic hai:** dono exe start par check karte hain ke Ethernet cable laga hai aur koi normal IP nahi
  (direct PC-to-PC). Tab A ko `192.168.1.10`, B ko `192.168.1.20` khud set kar dete hain, firewall (TCP 5000, UDP 5005, ping) khol dete hain,
  aur program band hone par adapter wapas automatic (DHCP) ho jata hai. Wi-Fi ya router wale Ethernet (jisme pehle se IP ho) ko chheda nahi jata.
  (`setup_lan_ip_*.bat` ab sirf backup hain.)

## 3. Naya page: "🎞️ CapCut Export → Computer B"
1. CapCut mein edit karein (project auto-save hota hai).
2. Page par latest project khud select hota hai; summary dikhti hai (clips, text, kya reproduce nahi hoga).
3. **"🚀 Export on Computer B"** dabayen → media upload → B par render (NVENC GPU, warna CPU) → video wapas A par
   (SHA-256 verified) `Videos\CapCut\<project>_ComputerB.mp4` mein.
4. **Auto-start:** "Activate Auto-Start on Export" on karein; phir CapCut mein Export dabayen. Jaise hi CapCut export folder mein
   nayi file banata hai, B par render khud shuru ho jata hai. CapCut ka apna local export cancel kar dein (warna A ka CPU/GPU bhi use hoga).
   Agar aapke CapCut version mein file sirf export ke END par banti hai to big button use karein.

## 4. Effects ka sach
CapCut ke asli effect packs/animations cloud ke closed-source assets hain, unki pixel-exact copy mumkin nahi. B par ye **look-alike** ban kar render hote hain:
- ✔ transitions (dissolve/slide/zoom/spin), in/out/loop animations (fade, zoom, slide, spin, pulse, swing), keyframes (position/scale/rotation/alpha),
  filters & adjustments (B&W, warm/cool, vintage, cinematic, vivid, brightness/contrast/saturation...), effects (blur, vignette, grain, glitch, sharpen...),
  masks (circle/rect/linear), static stickers (image file).
- ✘ Jo naam map nahi hota (e.g. koi unknown effect pack) page par "NOT reproduced" mein likha aata hai aur render mein skip hota hai. Kuch nahi chhupta.
- Effects/animations wale layers CPU par `perspective` filter se bante hain, isliye plain cut se zyada time lete hain.
- Text ka size/font approximate hai (`TEXT_PX_PER_SIZE` in `server/timeline_renderer.py`).
- Sirf locally banaye CapCut International projects (plain JSON) parhe ja sakte hain. Encrypted draft par saaf error aata hai.
- Media files A par original jagah par maujood hon (CapCut "Stay in original location").

## 5. Bug fix
Purane tab "CapCut Remote Render & Live Watch" mein `_update_files_view()` method missing thi (Offload Draft par crash) — fix kar di.

## 6. Naya UI (Figma se)
Dono apps ka UI Figma file "CSC-334 Remote Render — Client & Server UI" mein design hua (light, soft, bina neon: halka grey background,
safed cards, ek muted indigo accent, status ke liye muted green/amber/red). Colors/radius wahin ki Figma variables se `client/theme.py`
(aur `server/theme.py`, same file) mein aaye hain. Rang badalna ho to sirf `theme.py` ka `P` dictionary edit karein.
