#!/bin/bash
# Kiosk auto-start script. Add to lxsession autostart:
#   @/home/pi/kiosk_project/launcher.sh
exec "$(dirname "$0")/run.sh"
