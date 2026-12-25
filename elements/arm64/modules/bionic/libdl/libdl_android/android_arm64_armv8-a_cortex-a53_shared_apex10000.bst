kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst
- arm64/modules/bionic/libdl/libdl_android/android_arm64_armv8-a_cortex-a53_static_apex10000_sabi.bst
- arm64/modules/bionic/linker/ld-android/android_arm64_armv8-a_cortex-a53_shared_apex10000.bst
- arm64/modules/bionic/libc/crt_pad_segment/android_arm64_armv8-a_cortex-a53_apex10000.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libdl/libdl_android/android_arm64_armv8-a_cortex-a53_shared_apex10000.ninja
- kind: aosp_tree
  files:
  - bionic/libdl/libdl_android.map.txt

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_shared_apex10000.ninja
  output: out/soong/.intermediates/bionic/libdl/libdl_android/android_arm64_armv8-a_cortex-a53_shared_apex10000
