# The files that unkernel (https://github.com/martinbrook/unkernel) starts the Android of products/kw_arm64 from.
# Written by hand, as nothing in Android makes them: Soong ends at the images.
#
# system.raw, vendor.raw and initrd.cpio are what its web page reads from KW_ANDROID_DIR. The other names are for
# test/android/aosp-boot.sh there, which starts Android from the command line.
#
# Needs elements/android generated with "--product-dir products/kw_arm64", see README.md

kind: script

build-depends:
- android-tools/base.bst
- android/modules/external/lz4/programs/lz4/linux_glibc_x86_64.bst
- android/modules/kw_arm64_generated_ramdisk_image/android_common.bst
- android/modules/kw_arm64_generated_system_image/android_common.bst
- android/modules/kw_arm64_generated_userdata_image/android_common.bst
- android/modules/kw_arm64_generated_vendor_image/android_common.bst
- android/modules/kw_arm64_generated_vendor_ramdisk_image/android_common.bst

environment:
  PATH: "%{aosp-root}/prebuilts/build-tools/path/linux-x86"

variables:
  images: "%{aosp-root}/out/soong/.intermediates/kw_arm64_generated"
  lz4: "%{aosp-root}/out/host/linux-x86/bin/lz4"

config:
  commands:
  - |
    set -e
    mkdir -p %{install-root}
    cd %{install-root}
    cp %{images}_system_image/android_common/system.img system.raw
    cp %{images}_vendor_image/android_common/vendor.img vendor.raw
    cp %{images}_userdata_image/android_common/userdata.img .
    cp %{images}_ramdisk_image/android_common/ramdisk.img .
    cp %{images}_vendor_ramdisk_image/android_common/vendor_ramdisk.img .
    ln -s system.raw system.img
    ln -s vendor.raw vendor.img
  # The kernel takes several archives one after the other, but its LZ4 support is off
  - |
    set -e
    cd %{install-root}
    %{lz4} -dc ramdisk.img > initrd.cpio
    %{lz4} -dc vendor_ramdisk.img >> initrd.cpio
