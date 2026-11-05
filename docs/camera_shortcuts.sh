# ===== MicroFlow camera shortcuts =====
CAM="$HOME/Documents/cameraCode/camera.py"
PIC="$HOME/Pictures"
VID="$HOME/Videos"
_stamp() { date +%Y-%m-%d_%H-%M-%S; }
_ip() { hostname -I | awk '{print $1}'; }
# focus in cm -> lens setting (100 / cm)
_focus() {
  [ -n "$1" ] && echo "--af manual --lens $(awk "BEGIN{print 100/$1}")"
}
# photo NAME [FOCUS_CM]
photo() {
  python3 "$CAM" $(_focus "$2") still \
    -o "$PIC/${1:-photo}_$(_stamp).jpg"
}
# video NAME SECONDS [FOCUS_CM]
video() {
  python3 "$CAM" $(_focus "$3") video \
    -o "$VID/${1:-video}_$(_stamp).mp4" \
    -t "${2:-10}" --size 1280x720
}
# timelapse NAME EVERY_SECONDS HOW_MANY [FOCUS_CM]
timelapse() {
  python3 "$CAM" $(_focus "$4") timelapse \
    -d "$PIC/${1:-timelapse}_$(_stamp)" \
    -i "${2:-60}" -n "${3:-10}"
}
liveview() {
  echo "Open http://$(_ip):8000  (Ctrl+C to stop)"
  python3 "$CAM" stream --port 8000
}
camhelp() {
  echo "photo NAME [FOCUS_CM]"
  echo "video NAME SECONDS [FOCUS_CM]"
  echo "timelapse NAME EVERY_SEC HOW_MANY [FOCUS_CM]"
  echo "liveview  ->  http://$(_ip):8000"
  echo "Photos    ->  http://$(_ip):8080"
  echo "Videos    ->  http://$(_ip):1928"
}
# ======================================
