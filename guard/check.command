#!/bin/bash
set -eu
exec __PYTHON__ -E -s -B "$HOME/.config/claude-residential/check.py"
