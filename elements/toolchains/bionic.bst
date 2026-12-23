# Android's C library to link against: headers, crt objects and the stubs of
# libc, libm and libdl, as published for the Android 17 runtime module

kind: import

sources:
- kind: aosp_git
  url: aosp:platform/prebuilts/runtime
  track: android-17.0.0_r2
  ref: d769e86cf3ad76131291e2f54aad78bcfbadd81f
  paths:
  - mainline/runtime/sdk/android/arm64
  - mainline/runtime/sdk/android/x86_64

config:
  target: "%{aosp-root}/prebuilts/runtime"
