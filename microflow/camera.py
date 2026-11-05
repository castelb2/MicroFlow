#!/usr/bin/env python3
"""Raspberry Pi Camera Module 3 (IMX708) driver for the MicroFlow rig.

Targets a Raspberry Pi Zero 2 W running Raspberry Pi OS Bookworm with
Picamera2 / libcamera. Configurations are sized for the Zero's 512 MB RAM
(few buffers, 1080p video max, full-res stills only on demand).

Command-line usage:
    python3 -m microflow.camera info
    python3 -m microflow.camera still  -o chip.jpg [--af auto|continuous|manual --lens 8.0]
    python3 -m microflow.camera video  -o run.mp4 -t 30 [--size 1280x720 --fps 30]
    python3 -m microflow.camera timelapse -d frames/ -i 5 -n 120
    python3 -m microflow.camera stream --port 8000      # MJPEG at http://<pi>:8000/

Library usage:
    from microflow.camera import MicroFlowCamera
    with MicroFlowCamera() as cam:
        cam.set_focus("manual", lens_position=10.0)   # ~10 cm focus distance
        cam.capture_still("chip.jpg")
"""

from __future__ import annotations

import argparse
import io
import logging
import os
import socketserver
import threading
import time
from datetime import datetime
from http import server
from pathlib import Path

from libcamera import controls
from picamera2 import Picamera2
from picamera2.encoders import H264Encoder, MJPEGEncoder, Quality
from picamera2.outputs import FfmpegOutput, FileOutput

log = logging.getLogger("microflow.camera")

# IMX708 full resolution is 4608x2592. Lens position is in dioptres (1/m):
# 0.0 = infinity, ~10.0 = 10 cm (closest the standard Camera Module 3 focuses).
STILL_SIZE = (4608, 2592)
PREVIEW_SIZE = (1280, 720)


def _parse_size(text: str) -> tuple[int, int]:
    w, h = text.lower().split("x")
    return int(w), int(h)


class MicroFlowCamera:
    """Thin wrapper around Picamera2 for stills, video, time-lapse and streaming."""

    def __init__(self, camera_num: int = 0, hflip: bool = False, vflip: bool = False):
        if not Picamera2.global_camera_info():
            raise RuntimeError(
                "No camera detected. Check the ribbon cable (Zero needs the 22-pin "
                "'mini' cable), and that /boot/firmware/config.txt has camera_auto_detect=1."
            )
        self.picam2 = Picamera2(camera_num)
        self._transform = None
        if hflip or vflip:
            from libcamera import Transform
            self._transform = Transform(hflip=int(hflip), vflip=int(vflip))
        self._mode = None
        self._af_mode = "continuous"
        # User controls (focus/exposure) re-applied every time the pipeline is reconfigured.
        self._controls: dict = {"AfMode": controls.AfModeEnum.Continuous}

    # ---------- lifecycle ----------
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def close(self):
        try:
            if self.picam2.started:
                self.picam2.stop()
        finally:
            self.picam2.close()

    def _configure(self, mode: str, size: tuple[int, int] | None = None, fps: float | None = None):
        """(Re)configure the pipeline. Modes: 'still', 'video', 'preview'."""
        key = (mode, size, fps)
        if self._mode == key:
            return
        if self.picam2.started:
            self.picam2.stop()

        extra = {"transform": self._transform} if self._transform else {}
        ctrl = dict(self._controls)
        if fps:
            frame_us = int(1_000_000 / fps)
            ctrl["FrameDurationLimits"] = (frame_us, frame_us)

        if mode == "still":
            # buffer_count=1 keeps memory use low enough for the Zero 2 W at 12 MP.
            cfg = self.picam2.create_still_configuration(
                main={"size": size or STILL_SIZE}, buffer_count=1, controls=ctrl, **extra
            )
        elif mode == "video":
            cfg = self.picam2.create_video_configuration(
                main={"size": size or (1920, 1080), "format": "YUV420"},
                buffer_count=4, controls=ctrl, **extra,
            )
        else:  # preview / stream / timelapse
            cfg = self.picam2.create_video_configuration(
                main={"size": size or PREVIEW_SIZE, "format": "YUV420"},
                buffer_count=3, controls=ctrl, **extra,
            )
        self.picam2.configure(cfg)
        self.picam2.start()
        self._mode = key
        time.sleep(1.0)  # let AE/AWB settle

    # ---------- controls ----------
    def _apply(self, c: dict):
        self._controls.update(c)
        if self.picam2.started:
            self.picam2.set_controls(c)

    def set_focus(self, mode: str = "continuous", lens_position: float | None = None):
        """mode: 'continuous', 'auto' (one-shot, triggered at capture) or 'manual'."""
        if mode == "manual":
            if lens_position is None:
                raise ValueError("manual focus needs lens_position (dioptres, 0=inf, ~10=10cm)")
            self._apply({"AfMode": controls.AfModeEnum.Manual,
                         "LensPosition": float(lens_position)})
        elif mode == "auto":
            self._controls.pop("LensPosition", None)
            self._apply({"AfMode": controls.AfModeEnum.Auto})
        elif mode == "continuous":
            self._controls.pop("LensPosition", None)
            self._apply({"AfMode": controls.AfModeEnum.Continuous})
        else:
            raise ValueError(f"unknown focus mode {mode!r}")
        self._af_mode = mode

    def set_exposure(self, exposure_us: int | None = None, gain: float | None = None):
        """Fix exposure/gain for repeatable imaging. Pass None for both to return to auto."""
        if exposure_us is None and gain is None:
            for k in ("ExposureTime", "AnalogueGain"):
                self._controls.pop(k, None)
            self._apply({"AeEnable": True})
            return
        c = {"AeEnable": False}
        if exposure_us is not None:
            c["ExposureTime"] = int(exposure_us)
        if gain is not None:
            c["AnalogueGain"] = float(gain)
        self._apply(c)

    def _autofocus_if_needed(self):
        if self._af_mode == "auto":
            ok = self.picam2.autofocus_cycle()
            log.info("autofocus %s", "succeeded" if ok else "FAILED")

    # ---------- capture ----------
    def capture_still(self, path: str | os.PathLike, size: tuple[int, int] | None = None) -> Path:
        self._configure("still", size)
        self._autofocus_if_needed()
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        meta = self.picam2.capture_file(str(path))
        log.info("still saved: %s (exp=%sus gain=%.2f lens=%s)", path,
                 meta.get("ExposureTime"), meta.get("AnalogueGain", 0), meta.get("LensPosition"))
        return path

    def record_video(self, path: str | os.PathLike, seconds: float,
                     size: tuple[int, int] = (1920, 1080), fps: float = 30,
                     bitrate: int = 8_000_000) -> Path:
        """Record H.264 using the hardware encoder. .mp4 needs ffmpeg; .h264 writes raw stream."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._configure("video", size, fps)
        self._autofocus_if_needed()
        encoder = H264Encoder(bitrate=bitrate)
        output = FfmpegOutput(str(path)) if path.suffix.lower() in (".mp4", ".mkv") \
            else FileOutput(str(path))
        self.picam2.start_recording(encoder, output)
        log.info("recording %ss -> %s", seconds, path)
        try:
            time.sleep(seconds)
        finally:
            self.picam2.stop_recording()
            self._mode = None  # stop_recording stops the camera
        return path

    def timelapse(self, directory: str | os.PathLike, interval: float, count: int,
                  size: tuple[int, int] | None = None) -> list[Path]:
        """Capture `count` JPEGs every `interval` seconds (count=0 runs forever)."""
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        self._configure("preview", size or (2304, 1296))
        files, i = [], 0
        next_t = time.monotonic()
        while count == 0 or i < count:
            self._autofocus_if_needed()
            name = directory / f"frame_{i:05d}_{datetime.now():%Y%m%d_%H%M%S}.jpg"
            self.picam2.capture_file(str(name))
            files.append(name)
            log.info("timelapse %d -> %s", i, name)
            i += 1
            next_t += interval
            time.sleep(max(0.0, next_t - time.monotonic()))
        return files

    def stream(self, port: int = 8000, size: tuple[int, int] = PREVIEW_SIZE, fps: float = 15):
        """Serve a live MJPEG stream (hardware encoder) at http://<pi-ip>:<port>/."""
        self._configure("preview", size, fps)
        out = _StreamingOutput()
        self.picam2.start_recording(MJPEGEncoder(), FileOutput(out), quality=Quality.MEDIUM)
        handler = _make_handler(out, size)
        httpd = _ThreadedHTTPServer(("", port), handler)
        log.info("streaming on http://0.0.0.0:%d/  (Ctrl+C to stop)", port)
        try:
            httpd.serve_forever()
        finally:
            httpd.server_close()
            self.picam2.stop_recording()
            self._mode = None


# ---------- MJPEG streaming helpers ----------
class _StreamingOutput(io.BufferedIOBase):
    def __init__(self):
        self.frame = None
        self.condition = threading.Condition()

    def write(self, buf):
        with self.condition:
            self.frame = buf
            self.condition.notify_all()


class _ThreadedHTTPServer(socketserver.ThreadingMixIn, server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _make_handler(output: _StreamingOutput, size):
    page = (f"<html><head><title>MicroFlow camera</title></head><body style='margin:0;"
            f"background:#111'><img src='stream.mjpg' style='max-width:100%' "
            f"width='{size[0]}' height='{size[1]}'/></body></html>").encode()

    class Handler(server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
            elif self.path == "/stream.mjpg":
                self.send_response(200)
                self.send_header("Cache-Control", "no-cache, private")
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=FRAME")
                self.end_headers()
                try:
                    while True:
                        with output.condition:
                            output.condition.wait()
                            frame = output.frame
                        self.wfile.write(b"--FRAME\r\nContent-Type: image/jpeg\r\n")
                        self.wfile.write(f"Content-Length: {len(frame)}\r\n\r\n".encode())
                        self.wfile.write(frame)
                        self.wfile.write(b"\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    log.info("stream client %s disconnected", self.client_address)
            else:
                self.send_error(404)

        def log_message(self, fmt, *args):
            log.debug(fmt, *args)

    return Handler


# ---------- CLI ----------
def main(argv=None):
    p = argparse.ArgumentParser(description="Camera Module 3 control for MicroFlow (Pi Zero 2 W)")
    p.add_argument("--hflip", action="store_true")
    p.add_argument("--vflip", action="store_true")
    p.add_argument("--af", choices=["continuous", "auto", "manual"], default="continuous",
                   help="autofocus mode")
    p.add_argument("--lens", type=float, help="lens position in dioptres for --af manual")
    p.add_argument("--exposure", type=int, help="fixed exposure time in microseconds")
    p.add_argument("--gain", type=float, help="fixed analogue gain")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("info", help="list detected cameras and sensor modes")

    s = sub.add_parser("still", help="capture a full-resolution JPEG/PNG")
    s.add_argument("-o", "--output", default=f"still_{datetime.now():%Y%m%d_%H%M%S}.jpg")
    s.add_argument("--size", type=_parse_size, help="e.g. 2304x1296 (default 4608x2592)")

    v = sub.add_parser("video", help="record H.264 video")
    v.add_argument("-o", "--output", default=f"video_{datetime.now():%Y%m%d_%H%M%S}.mp4")
    v.add_argument("-t", "--time", type=float, default=10.0, help="seconds")
    v.add_argument("--size", type=_parse_size, default=(1920, 1080))
    v.add_argument("--fps", type=float, default=30)
    v.add_argument("--bitrate", type=int, default=8_000_000)

    t = sub.add_parser("timelapse", help="capture JPEGs at a fixed interval")
    t.add_argument("-d", "--dir", default="timelapse")
    t.add_argument("-i", "--interval", type=float, default=5.0, help="seconds between frames")
    t.add_argument("-n", "--count", type=int, default=0, help="number of frames (0 = forever)")
    t.add_argument("--size", type=_parse_size)

    st = sub.add_parser("stream", help="live MJPEG stream over HTTP")
    st.add_argument("--port", type=int, default=8000)
    st.add_argument("--size", type=_parse_size, default=PREVIEW_SIZE)
    st.add_argument("--fps", type=float, default=15)

    a = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")

    if a.cmd == "info":
        for i, c in enumerate(Picamera2.global_camera_info()):
            print(f"[{i}] {c}")
        if Picamera2.global_camera_info():
            with Picamera2(0) as cam:
                for m in cam.sensor_modes:
                    print(f"  mode {m['size']} @ {m['fps']:.1f} fps, {m['format']}")
        return

    with MicroFlowCamera(hflip=a.hflip, vflip=a.vflip) as cam:
        cam.set_focus(a.af, a.lens)
        if a.exposure or a.gain:
            cam.set_exposure(a.exposure, a.gain)
        try:
            if a.cmd == "still":
                print(cam.capture_still(a.output, a.size))
            elif a.cmd == "video":
                print(cam.record_video(a.output, a.time, a.size, a.fps, a.bitrate))
            elif a.cmd == "timelapse":
                cam.timelapse(a.dir, a.interval, a.count, a.size)
            elif a.cmd == "stream":
                cam.stream(a.port, a.size, a.fps)
        except KeyboardInterrupt:
            log.info("stopped by user")


if __name__ == "__main__":
    main()
