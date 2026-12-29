#!/bin/bash
set -eu
umask 077
root="$HOME/.config/claude-residential"
mkdir -p "$HOME/Documents/ClaudeCode" "$HOME/.claude-a"
cd "$HOME/Documents/ClaudeCode"
exec /usr/bin/env -i HOME="$HOME" USER="$USER" LOGNAME="${LOGNAME:-$USER}" \
 SHELL="${SHELL:-/bin/zsh}" TMPDIR="${TMPDIR:-/tmp}" TERM="${TERM:-xterm-256color}" \
 PATH="$root/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" \
 "$root/bin/claude-a" "$@"
