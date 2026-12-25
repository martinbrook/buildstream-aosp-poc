kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst
- x86_64/modules/external/libpng/libpng/android_x86_64_silvermont_static.bst
- x86_64/modules/external/zlib/libz/android_x86_64_silvermont_shared.bst
- x86_64/modules/prebuilts/clang/host/linux-x86/libc++/android_x86_64_silvermont_shared.bst
- x86_64/modules/bionic/libc/libc/android_x86_64_silvermont_shared_current.bst
- x86_64/modules/bionic/libm/libm/android_x86_64_silvermont_shared_current.bst
- x86_64/modules/bionic/libdl/libdl/android_x86_64_silvermont_shared_current.bst
- x86_64/modules/bionic/libc/crtbegin_so/android_x86_64_silvermont.bst
- x86_64/modules/bionic/libc/crtend_so/android_x86_64_silvermont.bst
- x86_64/modules/bionic/libc/crt_pad_segment/android_x86_64_silvermont.bst

sources:
- kind: local
  path: elements/x86_64/modules/external/libpng/libpng/android_x86_64_silvermont_shared.ninja

config:
  ninja-file: android_x86_64_silvermont_shared.ninja
  output: out/soong/.intermediates/external/libpng/libpng/android_x86_64_silvermont_shared
