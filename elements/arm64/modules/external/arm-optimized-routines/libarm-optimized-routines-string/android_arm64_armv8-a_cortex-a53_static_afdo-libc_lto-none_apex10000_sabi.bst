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
- arm64/headers/external/arm-optimized-routines/string/aarch64.bst

sources:
- kind: local
  path: elements/arm64/modules/external/arm-optimized-routines/libarm-optimized-routines-string/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja
- kind: aosp_tree
  files:
  - external/arm-optimized-routines/string/aarch64/memchr-mte.S
  - external/arm-optimized-routines/string/aarch64/memchr.S
  - external/arm-optimized-routines/string/aarch64/memcmp.S
  - external/arm-optimized-routines/string/aarch64/memcpy-advsimd.S
  - external/arm-optimized-routines/string/aarch64/memcpy-sve.S
  - external/arm-optimized-routines/string/aarch64/memcpy.S
  - external/arm-optimized-routines/string/aarch64/memmove-mops.S
  - external/arm-optimized-routines/string/aarch64/memrchr.S
  - external/arm-optimized-routines/string/aarch64/memset-mops.S
  - external/arm-optimized-routines/string/aarch64/memset-sve.S
  - external/arm-optimized-routines/string/aarch64/memset.S
  - external/arm-optimized-routines/string/aarch64/stpcpy.S
  - external/arm-optimized-routines/string/aarch64/strchrnul-mte.S
  - external/arm-optimized-routines/string/aarch64/strchrnul.S
  - external/arm-optimized-routines/string/aarch64/strchr-mte.S
  - external/arm-optimized-routines/string/aarch64/strchr.S
  - external/arm-optimized-routines/string/aarch64/strcmp.S
  - external/arm-optimized-routines/string/aarch64/strcpy.S
  - external/arm-optimized-routines/string/aarch64/strlen-mte.S
  - external/arm-optimized-routines/string/aarch64/strlen.S
  - external/arm-optimized-routines/string/aarch64/strncmp.S
  - external/arm-optimized-routines/string/aarch64/strnlen.S
  - external/arm-optimized-routines/string/aarch64/strrchr-mte.S
  - external/arm-optimized-routines/string/aarch64/strrchr.S
  - external/arm-optimized-routines/string/aarch64/__mtag_tag_region.S
  - external/arm-optimized-routines/string/aarch64/__mtag_tag_zero_region.S
  - external/arm-optimized-routines/string/aarch64/check-arch.S
  - external/arm-optimized-routines/string/aarch64/memcpy-mops.S

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja
  output: out/soong/.intermediates/external/arm-optimized-routines/libarm-optimized-routines-string/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi
