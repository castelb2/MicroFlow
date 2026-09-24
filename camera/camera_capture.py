#!/usr/bin/env python3
"""Live camera preview on the Pi's monitor; press Enter to save a photo.

Run on the Raspberry Pi (Zero 2W + Pi camera module) with Picamera2:
    sudo apt install -y python3-picamera2

The preview is shown on the monitor plugged into the Pi. Keystrokes are
read from the terminal, so you can run this over SSH from your computer
and hit Enter there to take pictures.

    python3 camera_capture.py                 # save into ./captures
    python3 camera_capture.py --full-res      # full sensor resolution stills
    python3 camera_capture.py -o ~/images --prefix chip
"""

import argparse
import os
import time
from datetime import datetime
from pathlib import Path

from picamera2 import Picamera2, Preview


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-o", "--output-dir", default="captures",
                   help="folder to save images in (default: ./captures)")
    p.add_argument("--prefix", default="img", help="filename prefix (default: img)")
    p.add_argument("--full-res", action="store_true",
                   help="briefly switch to full sensor resolution for each photo "
                        "(preview pauses ~1 s per capture)")
    p.add_argument("--preview-size", type=int, nargs=2, default=(1280, 720),
                   metavar=("W", "H"), help="preview / default capture size (default: 1280 720)")
    p.add_argument("--preview", choices=("auto", "qtgl", "drm", "null"), default="auto",
                   help="qtgl = inside the desktop, drm = console without desktop, "
                        "null = no preview (default: auto)")
    return p.parse_args()


def pick_preview(choice):
    if choice == "auto":
        # A desktop session exposes DISPLAY; without one draw straight to HDMI.
        choice = "qtgl" if os.environ.get("DISPLAY") else "drm"
    return {"qtgl": Preview.QTGL, "drm": Preview.DRM, "null": Preview.NULL}[choice]


def main():
    args = parse_args()
    out_dir = Path(args.output_dir).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)

    picam2 = Picamera2()
    preview_config = picam2.create_preview_configuration(main={"size": tuple(args.preview_size)})
    # buffer_count=1 keeps memory use low on the Zero 2W's 512 MB of RAM.
    still_config = picam2.create_still_configuration(buffer_count=1)
    picam2.configure(preview_config)

    w, h = args.preview_size
    picam2.start_preview(pick_preview(args.preview), x=0, y=0, width=w, height=h)
    picam2.start()
    time.sleep(1)  # let auto exposure / white balance settle

    print(f"Saving images to {out_dir.resolve()}")
    print("Press Enter to take a photo, type q + Enter (or Ctrl+C) to quit.")

    count = 0
    try:
        while True:
            if input().strip().lower() in ("q", "quit", "exit"):
                break
            path = out_dir / f"{args.prefix}_{datetime.now():%Y%m%d_%H%M%S_%f}.jpg"
            if args.full_res:
                picam2.switch_mode_and_capture_file(still_config, str(path))
            else:
                picam2.capture_file(str(path))
            count += 1
            print(f"[{count}] saved {path}")
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        picam2.stop_preview()
        picam2.stop()
        picam2.close()
        print(f"Done - {count} image(s) captured.")


if __name__ == "__main__":
    main()
