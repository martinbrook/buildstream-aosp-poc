# The com.android.runtime APEX with the dynamic linker and C library of arm64
# devices. The one that is checked in with Android 17 has not been updated
# since API level 34, but is good enough to run what does not use newer
# functions of the C library.

kind: import

sources:
- kind: aosp_git
  url: aosp:platform/prebuilts/runtime
  track: android-17.0.0_r2
  ref: d769e86cf3ad76131291e2f54aad78bcfbadd81f
  subdir: mainline/runtime/apex
  paths:
  - com.android.runtime-arm64.apex
