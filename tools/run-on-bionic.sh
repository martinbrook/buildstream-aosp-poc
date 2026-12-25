#!/bin/bash
# Run a command of system.bst with Android's dynamic linker and C library.
#
#   tools/run-on-bionic.sh [x86_64|arm64] COMMAND [ARGUMENT]...
#
# This is not an Android device: there is little else than /system, on top of
# the kernel of this machine.
#
# Both architectures use bionic as of Android 17: for x86_64 the prebuilt one
# for workstations, for arm64 the one that this project builds for devices.
#
# Needs bst and bwrap, and for arm64 qemu-aarch64-static, except on an arm64
# machine.

set -euo pipefail

arch=x86_64
case "${1:-}" in
    x86_64|arm64)
        arch="$1"
        shift
        ;;
esac
if [ $# -eq 0 ]; then
    sed -n '2,/^$/s/^# \?//p' "$0"
    exit 1
fi

project="$(dirname "$(dirname "$(realpath "$0")")")"
root="$(mktemp -d)"
trap 'rm -rf "${root}"' EXIT

checkout() {
    bst --no-interactive --directory "${project}" --option target_arch "${arch}" \
        artifact checkout --deps none --directory "$2" "$1" > "${root}/log" 2>&1 || {
        cat "${root}/log" >&2
        exit 1
    }
}

checkout system.bst "${root}/rootfs"
checkout "runtime/bionic-${arch}.bst" "${root}/bionic"
cp -r "${root}/bionic/system" "${root}/rootfs/"
environment=()
if [ "${arch}" = x86_64 ]; then
    checkout runtime/malloc-shim.bst "${root}/shim"
    cp -r "${root}/shim/system" "${root}/rootfs/"
    environment=(--setenv LD_PRELOAD /system/lib64/libmalloc_shim.so)
fi

bwrap=(bwrap --unshare-all --die-with-parent --bind "${root}/rootfs" / --proc /proc --dev /dev
       --tmpfs /tmp --clearenv --setenv PATH /system/bin "${environment[@]}")
case "${arch}-$(uname -m)" in
    x86_64-x86_64|arm64-aarch64)
        "${bwrap[@]}" "$@"
        ;;
    arm64-*)
        qemu="$(command -v qemu-aarch64-static)" || { echo "qemu-aarch64-static is needed" >&2; exit 1; }
        command="$1"
        shift
        case "${command}" in */*) ;; *) command="/system/bin/${command}" ;; esac
        "${bwrap[@]}" --ro-bind "${qemu}" /qemu /qemu "${command}" "$@"
        ;;
    *)
        echo "Cannot run ${arch} binaries on $(uname -m)" >&2
        exit 1
        ;;
esac
