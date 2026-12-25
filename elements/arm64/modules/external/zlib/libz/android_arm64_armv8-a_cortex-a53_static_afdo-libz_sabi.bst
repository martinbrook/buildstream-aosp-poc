kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/external/zlib.bst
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
- arm64/headers/external/zlib/contrib/optimizations.bst

sources:
- kind: local
  path: elements/arm64/modules/external/zlib/libz/android_arm64_armv8-a_cortex-a53_static_afdo-libz_sabi.ninja
- kind: aosp_tree
  files:
  - external/zlib/adler32.c
  - external/zlib/adler32_simd.c
  - external/zlib/compress.c
  - external/zlib/cpu_features.c
  - external/zlib/crc32.c
  - external/zlib/crc32_simd.c
  - external/zlib/crc_folding.c
  - external/zlib/deflate.c
  - external/zlib/gzclose.c
  - external/zlib/gzlib.c
  - external/zlib/gzread.c
  - external/zlib/gzwrite.c
  - external/zlib/infback.c
  - external/zlib/inffast.c
  - external/zlib/inftrees.c
  - external/zlib/trees.c
  - external/zlib/uncompr.c
  - external/zlib/zutil.c
  - external/zlib/contrib/optimizations/inffast_chunk.c
  - external/zlib/contrib/optimizations/inflate.c
  - toolchain/pgo-profiles/sampling/15845954-next/libz_arm64.afdo
  - external/zlib/inflate.c

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_afdo-libz_sabi.ninja
  output: out/soong/.intermediates/external/zlib/libz/android_arm64_armv8-a_cortex-a53_static_afdo-libz_sabi
