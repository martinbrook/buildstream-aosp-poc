kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst

sources:
- kind: local
  path: elements/arm64/modules/prebuilts/clang/host/linux-x86/libc++/android_arm64_armv8-a_cortex-a53_shared.ninja

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_shared.ninja
  output: out/soong/.intermediates/prebuilts/clang/host/linux-x86/libc++/android_arm64_armv8-a_cortex-a53_shared
