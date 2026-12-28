#!/bin/sh
# Start the test broker in WSL Docker. Run from Windows:  wsl -e sh "<this folder>/run-broker.sh"
# Ports are published on 127.0.0.1 only. Stop it with:  wsl -e docker rm -f pcm-mosquitto
HERE="$(cd "$(dirname "$0")" && pwd)"
docker rm -f pcm-mosquitto >/dev/null 2>&1
docker run -d --name pcm-mosquitto -p 127.0.0.1:1883:1883 -p 127.0.0.1:9001:9001 \
  -v "$HERE/mosquitto.conf:/mosquitto/config/mosquitto.conf:ro" -v pcm-mosquitto-data:/mosquitto/data eclipse-mosquitto:2
