# MicroFlow
Code for a Raspberry Pi Zero 2W controlled microfluidics chip with environmental sensor, IMU, peristaltic pump and active thermal control 

## Camera (Raspberry Pi Camera Module 3 on Pi Zero 2 W)

`microflow/camera.py` drives the Camera Module 3 (IMX708) with Picamera2: full-res stills,
hardware H.264 video, time-lapse and a live MJPEG stream you can open in a browser.

### Hardware / OS setup
1. Connect the camera with a **Pi Zero 22-pin → 15-pin ribbon cable** (the cable shipped with the
   camera is for full-size Pis and will not fit the Zero). Contacts face the board on the Zero.
2. Use Raspberry Pi OS **Bookworm** (32- or 64-bit Lite is fine). In `/boot/firmware/config.txt` keep
   `camera_auto_detect=1` (default). If it is not detected, add `dtoverlay=imx708` and reboot.
3. Install dependencies (use the apt packages, not pip, for Picamera2/libcamera):
   ```bash
   sudo apt update && sudo apt install -y python3-picamera2 ffmpeg --no-install-recommends
   ```
4. Check the camera: `rpicam-hello --list-cameras` (or `libcamera-hello --list-cameras` on older images).

The Zero 2 W only has 512 MB RAM; if 12 MP stills fail with a memory/CMA error, add
`dtoverlay=vc4-kms-v3d,cma-320` to `config.txt`, or capture at `--size 2304x1296`.

### Usage
```bash
python3 -m microflow.camera info                                  # detected camera + sensor modes
python3 -m microflow.camera still -o chip.jpg                     # 4608x2592 JPEG, continuous AF
python3 -m microflow.camera --af manual --lens 10 still -o chip.jpg   # fixed focus ~10 cm
python3 -m microflow.camera video -o run.mp4 -t 30 --size 1280x720 --fps 30
python3 -m microflow.camera --af manual --lens 8 --exposure 10000 --gain 1.0 \
        timelapse -d frames -i 5 -n 720                           # 1 h, fixed focus/exposure
python3 -m microflow.camera stream --port 8000                    # open http://<pi-ip>:8000/
```
Lens position is in dioptres: `0` = infinity, `10` ≈ 10 cm (closest focus of the standard module).
For repeatable microfluidics imaging, use manual focus and fixed exposure/gain.

From Python:
```python
from microflow.camera import MicroFlowCamera
with MicroFlowCamera() as cam:
    cam.set_focus("manual", lens_position=10.0)
    cam.set_exposure(exposure_us=8000, gain=1.0)
    cam.capture_still("data/chip.jpg")
    cam.record_video("data/flow.mp4", seconds=20, size=(1280, 720), fps=30)
```
