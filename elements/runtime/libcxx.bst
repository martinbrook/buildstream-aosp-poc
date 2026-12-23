# The C++ library that ends up in /system/lib64, which comes with clang

kind: import

sources:
- kind: aosp_git
  url: aosp:platform/prebuilts/clang/host/linux-x86
  track: android-17.0.0_r2
  ref: f2a51799ed27862d57ebe4e6411f4d6b41f89dd7
  subdir: clang-r596125/android_libc++/platform
  paths:
  - aarch64/lib/libc++.so
  - x86_64/lib/libc++.so

config:
  source: "%{clang-arch}/lib"
  target: "%{system-libdir}"
