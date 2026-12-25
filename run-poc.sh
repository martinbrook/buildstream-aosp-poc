#!/bin/bash
# Shortcuts for the most common commands, see README.md for the others

set -euo pipefail

cd "$(dirname "$(realpath "$0")")"

usage() {
    cat <<EOF
Usage: $0 COMMAND [x86_64|arm64]

  build   Build everything
  show    Show the state of all elements
  run     Build everything, then run the hello and smoke tests
  shell   Open a shell in the build sandbox of the hello program
EOF
}

command="${1:-help}"
arch="${2:-x86_64}"
case "${command}" in
    build|show|run|shell) ;;
    help) usage; exit ;;
    *) usage >&2; exit 1 ;;
esac

if [ ! -x .venv/bin/bst ]; then
    python3 -m venv .venv
    .venv/bin/pip install BuildStream==2.8.2 pyyaml pytest
fi
source .venv/bin/activate

bst=(bst --option target_arch "${arch}")
case "${command}" in
    build)
        "${bst[@]}" build all.bst
        ;;
    show)
        "${bst[@]}" show all.bst
        ;;
    run)
        "${bst[@]}" build all.bst
        tools/run-on-bionic.sh "${arch}" hello
        tools/run-on-bionic.sh "${arch}" smoke
        ;;
    shell)
        hello="$(sed -n 's/^- //p' "elements/${arch}/hello.bst")"
        "${bst[@]}" build --deps build "${hello}"
        "${bst[@]}" shell --build "${hello}"
        ;;
esac
