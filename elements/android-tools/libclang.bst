# The library that bindgen reads C headers with

kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - prebuilts/clang/host/linux-x86/clang-r596125/lib/libclang.so

runtime-depends:
- android-tools/clang.bst
