#!/bin/bash
# Put the images that Cuttlefish starts from into one folder, after "bst build android/images.bst"
#
#     tools/collect-images.sh DIRECTORY
#
# This can take several minutes, as BuildStream loads what each image is made of.

set -euo pipefail

if [ $# != 1 ]; then
    sed -n '2,/^$/s/^# \{0,1\}//p' "$0" >&2
    exit 1
fi
mkdir -p "$1"
directory="$(realpath "$1")"
cd "$(dirname "$(realpath "$0")")/.."

product=aosp_cf_x86_64_only_phone_generated
modules=()
for name in android_info.prop {boot,init_boot,vendor_boot,vbmeta,vbmeta_system,vbmeta_system_dlkm,vbmeta_vendor_dlkm,userdata,super}_image; do
    modules+=("${product}_${name}")
done
modules+=(packages/modules/Virtualization/guest/pvmfw/pvmfw_img)

scratch="$(mktemp -d "${directory}/.checkout-XXXXXX")"
trap 'rm -rf "${scratch}"' EXIT
for module in "${modules[@]}"; do
    elements=("elements/android/modules/${module}/"*.bst)
    if [ "${#elements[@]}" != 1 ] || [ ! -e "${elements[0]}" ]; then
        echo "No element for ${module}. Were they generated with --packaging?" >&2
        exit 1
    fi
    echo "${module##*/}"
    rm -rf "${scratch:?}/files"
    bst artifact checkout --deps none --directory "${scratch}/files" "${elements[0]#elements/}" 2> "${scratch}/log" ||
        { tail -20 "${scratch}/log" >&2; exit 1; }
    # Boot images are there once without their signature, too
    find "${scratch}/files" -type f ! -path '*/unsigned/*' \( -name '*.img' -o -name android-info.txt \) -exec mv -t "${directory}" {} +
done
ls -l "${directory}"
