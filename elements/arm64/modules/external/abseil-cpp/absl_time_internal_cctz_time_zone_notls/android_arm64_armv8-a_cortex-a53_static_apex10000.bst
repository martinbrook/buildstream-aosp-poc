kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/abseil-cpp/absl_time_internal_cctz_civil_time_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_config_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/headers/external/abseil-cpp.bst
- arm64/modules/external/abseil-cpp/absl_base_config_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_time_internal_cctz_civil_time_hdrs.bst
- arm64/headers/external/scudo/standalone/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/system/logging/liblog/include.bst
- arm64/headers/bionic/libc/system_properties/include.bst
- arm64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- arm64/modules/external/abseil-cpp/absl_time_internal_cctz_time_zone_hdrs.bst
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
- arm64/headers/external/abseil-cpp/absl/time/internal/cctz/src.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_time_internal_cctz_time_zone_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_fixed.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_format.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_if.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_impl.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_info.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_libc.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_lookup.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_posix.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/zone_info_source.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_name_win.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/cctz_benchmark.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/civil_time_detail.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/civil_time_test.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/test_time_zone_names.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_format_test.cc
  - external/abseil-cpp/absl/time/internal/cctz/src/time_zone_lookup_test.cc

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_time_internal_cctz_time_zone_notls/android_arm64_armv8-a_cortex-a53_static_apex10000
