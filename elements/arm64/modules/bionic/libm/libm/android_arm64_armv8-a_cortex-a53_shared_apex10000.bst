kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst
- arm64/modules/bionic/libm/libm/android_arm64_armv8-a_cortex-a53_static_apex10000_sabi.bst
- arm64/modules/external/arm-optimized-routines/libarm-optimized-routines-math/android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000_sabi.bst
- arm64/modules/external/llvm-libc/llvmlibm/android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000_sabi.bst
- arm64/modules/bionic/libc/libc/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libc/crtbegin_so/android_arm64_armv8-a_cortex-a53_apex10000.bst
- arm64/modules/bionic/libc/crtend_so/android_arm64_armv8-a_cortex-a53_apex10000.bst
- arm64/modules/bionic/libc/crt_pad_segment/android_arm64_armv8-a_cortex-a53_apex10000.bst
- arm64/modules/bionic/libm/libm.arm64.map.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libm/libm/android_arm64_armv8-a_cortex-a53_shared_apex10000.ninja

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_shared_apex10000.ninja
  output: out/soong/.intermediates/bionic/libm/libm/android_arm64_armv8-a_cortex-a53_shared_apex10000
