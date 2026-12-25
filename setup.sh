#!/bin/sh
# Einmal pro Sitzung: Pakete und Stimme (LibriVox, gemeinfrei) holen
set -e
pip install --break-system-packages -q piper-tts cairocffi numpy
mkdir -p "$HOME/.voices"
[ -d "$HOME/.voices/vits-piper-en_US-john-medium" ] || curl -sSfL https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_US-john-medium.tar.bz2 | tar -xjf - -C "$HOME/.voices"
