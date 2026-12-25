kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst
- arm64/modules/external/zlib/libz/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/prebuilts/clang/host/linux-x86/libc++/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/bionic/libc/libc/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libm/libm/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libdl/libdl/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libc/crtbegin_dynamic/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/bionic/libc/crtend_android/android_arm64_armv8-a_cortex-a53.bst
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
- arm64/headers/external/zlib/contrib/bench.bst

sources:
- kind: local
  path: elements/arm64/modules/external/zlib/zlib_bench/android_arm64_armv8-a_cortex-a53.ninja
- kind: aosp_tree
  files:
  - external/zlib/contrib/bench/zlib_bench.cc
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
  - external/zlib/inflate.c
  - external/zlib/inftrees.c
  - external/zlib/trees.c
  - external/zlib/uncompr.c
  - external/zlib/zutil.c

config:
  ninja-file: android_arm64_armv8-a_cortex-a53.ninja
  output: out/soong/.intermediates/external/zlib/zlib_bench/android_arm64_armv8-a_cortex-a53
