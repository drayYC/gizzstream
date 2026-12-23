#!/bin/bash
# The design on the Time Machine's own screen. It changes nothing on the box.
#   bash play.sh           everything, under the box's own knobs and buttons. Silent, saves nothing
#   bash play.sh bench     how fast this box draws and sends it, and how much memory it takes. About two minutes
#   bash play.sh bench --soak 20    the same, then 20 minutes of full-screen art with the box's temperature
#   bash play.sh check     every show on this box through the design. The app and the music keep going
here="$(cd "$(dirname "$0")" && pwd)"
python="$HOME/tm-env/bin/python"
[ -x "$python" ] || python=python3
what="${1:-hands}"
[ $# -gt 0 ] && shift
if [ "$what" = check ]; then  # needs no screen, so the app may keep playing
  exec nice -n 15 "$python" "$here/tools/boxcheck.py" "$@"
fi
case "$what" in
  hands|bench) ;;
  *) echo "Choose hands, bench or check."; exit 2 ;;
esac
start_again() { echo "Starting the app again."; sudo systemctl start timemachine; }
trap start_again EXIT
sudo systemctl stop timemachine
"$python" "$here/tools/$what.py" "$@"
