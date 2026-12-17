#!/bin/zsh
set -eu
umask 077
cd "${0:A:h}"
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
exec python3 -B iniciar.py "$@"
