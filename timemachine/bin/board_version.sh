#!/bin/bash

# Board v2 has the power button on GPIO3 (gpio-shutdown overlay), which frees GPIO21 for Rewind.
# Bookworm and Trixie keep config.txt in /boot/firmware; older images use /boot.
CONFIG=/boot/firmware/config.txt
[ -f "$CONFIG" ] || CONFIG=/boot/config.txt

read lines words chars filename <<<$(grep dtoverlay=gpio-shutdown "$CONFIG" 2>/dev/null | grep -v ^# | wc)

if [ "$lines" -eq "0" ]; then
   echo "version 1";
   exit 0
fi
echo "version 2"
