kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst
- arm64/modules/external/libpng/libpng/android_arm64_armv8-a_cortex-a53_static.bst
- arm64/modules/external/zlib/libz/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/prebuilts/clang/host/linux-x86/libc++/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/bionic/libc/libc/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libm/libm/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libdl/libdl/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libc/crtbegin_so/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/bionic/libc/crtend_so/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/bionic/libc/crt_pad_segment/android_arm64_armv8-a_cortex-a53.bst

sources:
- kind: local
  path: elements/arm64/modules/external/libpng/libpng/android_arm64_armv8-a_cortex-a53_shared.ninja

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_shared.ninja
  output: out/soong/.intermediates/external/libpng/libpng/android_arm64_armv8-a_cortex-a53_shared
