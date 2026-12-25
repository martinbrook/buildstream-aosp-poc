kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/abseil-cpp/absl_base_log_severity/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_raw_logging_internal/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_spinlock_wait/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_crc_cpu_detect/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_atomic_hook/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_config/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_core_headers/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_base_internal/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_meta_type_traits/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_cycleclock_internal/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_nullability/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_errno_saver/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_prefetch/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_memory/linux_glibc_x86_64_static.bst
- android-tools/host-sysroot.bst
- arm64/headers/external/abseil-cpp.bst
- arm64/modules/external/abseil-cpp/absl_base_config_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_core_headers_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_atomic_hook_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_meta_type_traits_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_base_internal_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_cycleclock_internal_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_nullability_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_errno_saver_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_log_severity_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_raw_logging_internal_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_spinlock_wait_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_crc_cpu_detect_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_endian_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_prefetch_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_memory_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_numeric_bits_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_crc_crc_internal_hdrs.bst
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
- arm64/headers/external/abseil-cpp/absl/crc/internal.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_crc_crc_internal/linux_glibc_x86_64_static.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/crc/internal/crc.cc
  - external/abseil-cpp/absl/crc/internal/crc_x86_arm_combined.cc
  - external/abseil-cpp/absl/crc/internal/cpu_detect.cc
  - external/abseil-cpp/absl/crc/internal/crc_cord_state.cc
  - external/abseil-cpp/absl/crc/internal/crc_cord_state_test.cc
  - external/abseil-cpp/absl/crc/internal/crc_memcpy_fallback.cc
  - external/abseil-cpp/absl/crc/internal/crc_memcpy_test.cc
  - external/abseil-cpp/absl/crc/internal/crc_memcpy_x86_arm_combined.cc
  - external/abseil-cpp/absl/crc/internal/crc_non_temporal_memcpy.cc
  - external/abseil-cpp/absl/crc/internal/non_temporal_memcpy_test.cc

config:
  ninja-file: linux_glibc_x86_64_static.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_crc_crc_internal/linux_glibc_x86_64_static
