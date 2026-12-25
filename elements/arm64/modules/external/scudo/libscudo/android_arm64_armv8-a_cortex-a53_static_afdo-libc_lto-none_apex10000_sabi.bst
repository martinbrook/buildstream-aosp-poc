kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/external/scudo/standalone/include.bst
- arm64/headers/bionic/libc.bst
- arm64/headers/external/scudo/config.bst
- arm64/headers/external/scudo.bst
- arm64/headers/bionic/libc/platform.bst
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
- arm64/headers/external/scudo/standalone.bst

sources:
- kind: local
  path: elements/arm64/modules/external/scudo/libscudo/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja
- kind: aosp_tree
  files:
  - external/scudo/standalone/checksum.cpp
  - external/scudo/standalone/common.cpp
  - external/scudo/standalone/condition_variable_linux.cpp
  - external/scudo/standalone/flags.cpp
  - external/scudo/standalone/flags_parser.cpp
  - external/scudo/standalone/linux.cpp
  - external/scudo/standalone/mem_map.cpp
  - external/scudo/standalone/mem_map_linux.cpp
  - external/scudo/standalone/release.cpp
  - external/scudo/standalone/report.cpp
  - external/scudo/standalone/report_linux.cpp
  - external/scudo/standalone/string_utils.cpp
  - external/scudo/standalone/timing.cpp
  - external/scudo/standalone/wrappers_c.cpp
  - external/scudo/standalone/crc32_hw.cpp
  - external/scudo/standalone/fuchsia.cpp
  - external/scudo/standalone/mem_map_fuchsia.cpp
  - external/scudo/standalone/trusty.cpp
  - external/scudo/standalone/wrappers_cpp.cpp
  - external/scudo/config/config_build_check.cpp
  - bionic/libc/arch-arm/cortex-a53/string/memcpy_base.S

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja
  output: out/soong/.intermediates/external/scudo/libscudo/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi
