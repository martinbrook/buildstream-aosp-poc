# Android 17's dynamic linker and C library to run x86_64 binaries with. This
# is the build of bionic that Android uses on Linux workstations, as there is
# no recent one for x86_64 devices: see runtime-apex.bst. It needs
# malloc-shim.bst to work.

kind: import

sources:
- kind: aosp_git
  url: aosp:platform/prebuilts/runtime
  track: android-17.0.0_r2
  ref: d769e86cf3ad76131291e2f54aad78bcfbadd81f
  subdir: mainline/runtime/host-exports/x86_64/bin
  paths:
  - linker64
  directory: bin
- kind: aosp_git
  url: aosp:platform/prebuilts/runtime
  track: android-17.0.0_r2
  ref: d769e86cf3ad76131291e2f54aad78bcfbadd81f
  subdir: mainline/runtime/sdk/linux_bionic/x86_64/lib
  paths:
  - libc.so
  - libdl.so
  - libdl_android.so
  - libm.so
  directory: lib64

config:
  target: /system
