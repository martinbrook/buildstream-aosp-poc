kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/external/arm-optimized-routines/math/include.bst
- arm64/headers/external/arm-optimized-routines.bst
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
- arm64/headers/system/logging/liblog/include.bst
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
- arm64/headers/external/arm-optimized-routines/math.bst

sources:
- kind: local
  path: elements/arm64/modules/external/arm-optimized-routines/libarm-optimized-routines-math/android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000_sabi.ninja
- kind: aosp_tree
  files:
  - external/arm-optimized-routines/math/cosf.c
  - external/arm-optimized-routines/math/exp.c
  - external/arm-optimized-routines/math/exp2.c
  - external/arm-optimized-routines/math/exp2f.c
  - external/arm-optimized-routines/math/exp2f_data.c
  - external/arm-optimized-routines/math/exp_data.c
  - external/arm-optimized-routines/math/expf.c
  - external/arm-optimized-routines/math/log.c
  - external/arm-optimized-routines/math/log2.c
  - external/arm-optimized-routines/math/log2_data.c
  - external/arm-optimized-routines/math/log2f.c
  - external/arm-optimized-routines/math/log2f_data.c
  - external/arm-optimized-routines/math/log_data.c
  - external/arm-optimized-routines/math/logf.c
  - external/arm-optimized-routines/math/logf_data.c
  - external/arm-optimized-routines/math/math_err.c
  - external/arm-optimized-routines/math/math_errf.c
  - external/arm-optimized-routines/math/pow.c
  - external/arm-optimized-routines/math/pow_log_data.c
  - external/arm-optimized-routines/math/powf.c
  - external/arm-optimized-routines/math/powf_log2_data.c
  - external/arm-optimized-routines/math/sincosf.c
  - external/arm-optimized-routines/math/sincosf_data.c
  - external/arm-optimized-routines/math/sinf.c
  - external/arm-optimized-routines/math/erf.c
  - external/arm-optimized-routines/math/erf_data.c
  - external/arm-optimized-routines/math/erff.c
  - external/arm-optimized-routines/math/erff_data.c
  - external/arm-optimized-routines/math/exp10.c
  - external/arm-optimized-routines/math/log10f.c
  - external/arm-optimized-routines/math/tgamma128.c

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000_sabi.ninja
  output: out/soong/.intermediates/external/arm-optimized-routines/libarm-optimized-routines-math/android_arm64_armv8-a_cortex-a53_static_lto-none_apex10000_sabi
