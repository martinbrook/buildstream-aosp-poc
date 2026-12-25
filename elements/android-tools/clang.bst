# The clang that Android is built with, in its place in the tree. bin/clang and bin/clang++ are wrappers that do not
# work in the sandbox: they are replaced with links to the compiler

kind: import

sources:
- kind: aosp_tree
  directory: aosp
  files:
  - prebuilts/clang/host/linux-x86/clang-r596125/AndroidVersion.txt
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/clang-22
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/ld.lld
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/lld
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/llvm-ar
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/llvm-nm
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/llvm-objcopy
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/llvm-objdump
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/llvm-readelf
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/llvm-readobj
  - prebuilts/clang/host/linux-x86/clang-r596125/bin/llvm-strip
  - prebuilts/clang/host/linux-x86/clang-r596125/android_libc++
  - prebuilts/clang/host/linux-x86/clang-r596125/include/c++
  - prebuilts/clang/host/linux-x86/clang-r596125/include/i386-unknown-linux-gnu
  - prebuilts/clang/host/linux-x86/clang-r596125/include/x86_64-unknown-linux-gnu
  - prebuilts/clang/host/linux-x86/clang-r596125/lib/clang
  - prebuilts/clang/host/linux-x86/clang-r596125/lib/i386-unknown-linux-gnu
  - prebuilts/clang/host/linux-x86/clang-r596125/lib/libxml2.so.16
  - prebuilts/clang/host/linux-x86/clang-r596125/lib/x86_64-unknown-linux-gnu
  - prebuilts/clang/host/linux-x86/clang-r596125/prebuilt_include
- kind: local
  path: sources/android-tools/clang
  directory: aosp/prebuilts/clang/host/linux-x86/clang-r596125/bin

runtime-depends:
- android-tools/base.bst
