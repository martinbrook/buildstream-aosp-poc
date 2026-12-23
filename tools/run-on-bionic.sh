#!/bin/bash
# Run a command of system.bst with Android's dynamic linker and C library.
#
#   tools/run-on-bionic.sh [x86_64|arm64] COMMAND [ARGUMENT]...
#
# This is not an Android device: there is little else than /system, on top of
# the kernel of this machine.
#
# For x86_64 this uses bionic as of Android 17. For arm64, all there is in
# Android's prebuilts is one of API level 34, which lacks newer functions: the
# api37 test is expected to fail with it.
#
# Needs bst and bwrap. For arm64 also unzip, debugfs (from e2fsprogs) and,
# except on an arm64 machine, qemu-aarch64-static.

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
environment=()
if [ "${arch}" = x86_64 ]; then
    checkout runtime/bionic-x86_64.bst "${root}/bionic"
    checkout runtime/malloc-shim.bst "${root}/shim"
    cp -r "${root}/bionic/system" "${root}/shim/system" "${root}/rootfs/"
    environment=(--setenv LD_PRELOAD /system/lib64/libmalloc_shim.so)
else
    # An APEX is a zip file with a file system image
    checkout runtime/runtime-apex.bst "${root}/apex"
    unzip -q "${root}/apex/com.android.runtime-${arch}.apex" apex_payload.img -d "${root}"
    runtime="${root}/rootfs/apex/com.android.runtime"
    mkdir -p "${runtime}"
    # This complains about not being able to set the owner of files
    debugfs -R "rdump / ${runtime}" "${root}/apex_payload.img" > /dev/null 2>&1
    [ -x "${runtime}/bin/linker64" ] || { echo "Failed to extract the APEX" >&2; exit 1; }

    # As on a device
    ln -s /apex/com.android.runtime/bin/linker64 "${root}/rootfs/system/bin/linker64"
    for lib in libc libm libdl; do
        ln -s "/apex/com.android.runtime/lib64/bionic/${lib}.so" "${root}/rootfs/system/lib64/${lib}.so"
    done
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
