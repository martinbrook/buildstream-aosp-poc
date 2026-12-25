kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/external/bzip2.bst
- arm64/headers/external/scudo/standalone/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/system/logging/liblog/include.bst
- arm64/headers/bionic/libc/system_properties/include.bst
- arm64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- arm64/headers/bionic/libc/include.bst
- arm64/headers/bionic/libc/kernel/uapi/asm-arm64.bst
- arm64/headers/bionic/libc/kernel/uapi.bst
- arm64/headers/bionic/libc/kernel/android/scsi.bst
- arm64/headers/bionic/libc/kernel/android/uapi.bst
- arm64/headers/system/core/include.bst
- arm64/headers/system/core/libcutils/include/cutils.bst
- arm64/headers/system/core/libsystem/include/system.bst
- arm64/headers/system/core/libutils/include/utils.bst
- arm64/headers/system/core/libutils/binder/include/utils.bst
- arm64/headers/system/core/libcutils/include/private.bst
- arm64/headers/system/media/audio/include.bst
- arm64/headers/hardware/libhardware/include.bst
- arm64/headers/hardware/libhardware/include_all/hardware.bst
- arm64/headers/hardware/libhardware_legacy/include.bst
- arm64/headers/hardware/ril/include.bst
- arm64/headers/frameworks/native/include.bst
- arm64/headers/frameworks/native/libs/binder/include/binder.bst
- arm64/headers/frameworks/native/libs/gui/include/gui.bst
- arm64/headers/frameworks/native/services/surfaceflinger/layerproto/include/layerproto.bst
- arm64/headers/frameworks/native/headers/media_plugin/media.bst
- arm64/headers/frameworks/native/libs/gui/include/private/gui.bst
- arm64/headers/frameworks/native/libs/ui/include/ui.bst
- arm64/headers/frameworks/native/opengl/include.bst
- arm64/headers/frameworks/av/include.bst
- arm64/headers/frameworks/av/media/libaudioprocessing/include/media.bst
- arm64/headers/frameworks/av/media/libeffects/factory/include/media.bst
- arm64/headers/frameworks/av/media/libmediaplayerservice/include.bst

sources:
- kind: local
  path: elements/arm64/modules/external/bzip2/libbz_cc/android_arm64_armv8-a_cortex-a53_static.ninja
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
  ninja-file: android_arm64_armv8-a_cortex-a53_static.ninja
  output: out/soong/.intermediates/external/bzip2/libbz_cc/android_arm64_armv8-a_cortex-a53_static
