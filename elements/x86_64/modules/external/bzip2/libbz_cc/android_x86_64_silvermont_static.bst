kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- x86_64/headers/external/bzip2.bst
- x86_64/headers/external/scudo/standalone/include.bst
- x86_64/headers/bionic/libc/async_safe/include.bst
- x86_64/headers/system/logging/liblog/include.bst
- x86_64/headers/bionic/libc/system_properties/include.bst
- x86_64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- x86_64/headers/bionic/libc/include.bst
- x86_64/headers/bionic/libc/kernel/uapi/asm-x86.bst
- x86_64/headers/bionic/libc/kernel/uapi.bst
- x86_64/headers/bionic/libc/kernel/android/scsi.bst
- x86_64/headers/bionic/libc/kernel/android/uapi.bst
- x86_64/headers/system/core/include.bst
- x86_64/headers/system/core/libcutils/include/cutils.bst
- x86_64/headers/system/core/libsystem/include/system.bst
- x86_64/headers/system/core/libutils/include/utils.bst
- x86_64/headers/system/core/libutils/binder/include/utils.bst
- x86_64/headers/system/core/libcutils/include/private.bst
- x86_64/headers/system/media/audio/include.bst
- x86_64/headers/hardware/libhardware/include.bst
- x86_64/headers/hardware/libhardware/include_all/hardware.bst
- x86_64/headers/hardware/libhardware_legacy/include.bst
- x86_64/headers/hardware/ril/include.bst
- x86_64/headers/frameworks/native/include.bst
- x86_64/headers/frameworks/native/libs/binder/include/binder.bst
- x86_64/headers/frameworks/native/libs/gui/include/gui.bst
- x86_64/headers/frameworks/native/services/surfaceflinger/layerproto/include/layerproto.bst
- x86_64/headers/frameworks/native/headers/media_plugin/media.bst
- x86_64/headers/frameworks/native/libs/gui/include/private/gui.bst
- x86_64/headers/frameworks/native/libs/ui/include/ui.bst
- x86_64/headers/frameworks/native/opengl/include.bst
- x86_64/headers/frameworks/av/include.bst
- x86_64/headers/frameworks/av/media/libaudioprocessing/include/media.bst
- x86_64/headers/frameworks/av/media/libeffects/factory/include/media.bst
- x86_64/headers/frameworks/av/media/libmediaplayerservice/include.bst

sources:
- kind: local
  path: elements/x86_64/modules/external/bzip2/libbz_cc/android_x86_64_silvermont_static.ninja
- kind: aosp_tree
  files:
  - external/bzip2/blocksort.c
  - external/bzip2/bzlib.c
  - external/bzip2/compress.c
  - external/bzip2/crctable.c
  - external/bzip2/decompress.c
  - external/bzip2/huffman.c
  - external/bzip2/randtable.c
  - external/bzip2/bzip2.c
  - external/bzip2/bzip2recover.c
  - external/bzip2/dlltest.c
  - external/bzip2/mk251.c
  - external/bzip2/spewG.c
  - external/bzip2/unzcrash.c

config:
  ninja-file: android_x86_64_silvermont_static.ninja
  output: out/soong/.intermediates/external/bzip2/libbz_cc/android_x86_64_silvermont_static
