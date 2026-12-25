kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst
- arm64/modules/external/zlib/libz/android_arm64_armv8-a_cortex-a53_static_afdo-libz_sabi.bst
- arm64/modules/bionic/libc/libc/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libm/libm/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libdl/libdl/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libc/crtbegin_so/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/bionic/libc/crtend_so/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/bionic/libc/crt_pad_segment/android_arm64_armv8-a_cortex-a53.bst

sources:
- kind: local
  path: elements/arm64/modules/external/zlib/libz/android_arm64_armv8-a_cortex-a53_shared.ninja
- kind: aosp_tree
  files:
  - toolchain/pgo-profiles/sampling/15845954-next/libz_arm64.afdo

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_shared.ninja
  output: out/soong/.intermediates/external/zlib/libz/android_arm64_armv8-a_cortex-a53_shared
