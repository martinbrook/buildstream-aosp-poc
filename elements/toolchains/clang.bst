# The clang that Android 17 is built with, reduced to what C and C++ need

kind: import

sources:
- kind: aosp_git
  url: aosp:platform/prebuilts/clang/host/linux-x86
  track: android-17.0.0_r2
  ref: f2a51799ed27862d57ebe4e6411f4d6b41f89dd7
  # Has to match clang-version and clang-major in project.conf
  subdir: clang-r596125
  paths:
  - AndroidVersion.txt
  - bin/clang-22
  - bin/ld.lld
  - bin/lld
  - bin/llvm-ar
  - bin/llvm-objcopy
  - bin/llvm-readelf
  - bin/llvm-readobj
  - bin/llvm-strip
  - lib/libxml2.so.16
  - lib/clang/22/include
  - lib/clang/22/lib/linux/aarch64/libunwind.a
  - lib/clang/22/lib/linux/x86_64/libunwind.a
  - lib/clang/22/lib/linux/libclang_rt.builtins-aarch64-android.a
  - lib/clang/22/lib/linux/libclang_rt.builtins-x86_64-android.a
  - include/c++/v1
  - android_libc++/platform/aarch64
  - android_libc++/platform/x86_64

config:
  target: "%{clang-dir}"
