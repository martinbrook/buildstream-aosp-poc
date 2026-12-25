kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst

sources:
- kind: local
  path: elements/x86_64/modules/prebuilts/clang/host/linux-x86/libc++/android_x86_64_silvermont_shared.ninja

config:
  ninja-file: android_x86_64_silvermont_shared.ninja
  output: out/soong/.intermediates/prebuilts/clang/host/linux-x86/libc++/android_x86_64_silvermont_shared
