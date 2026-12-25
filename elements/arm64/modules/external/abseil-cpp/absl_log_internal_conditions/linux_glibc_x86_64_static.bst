kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/abseil-cpp/absl_base_log_severity/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_raw_logging_internal/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_spinlock_wait/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_log_internal_voidify/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_config/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_core_headers/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_atomic_hook/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_base_internal/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_meta_type_traits/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_cycleclock_internal/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_nullability/linux_glibc_x86_64_static.bst
- arm64/modules/external/abseil-cpp/absl_base_errno_saver/linux_glibc_x86_64_static.bst
- android-tools/host-sysroot.bst
- arm64/headers/external/abseil-cpp.bst
- arm64/modules/external/abseil-cpp/absl_base_config_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_core_headers_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_log_internal_voidify_hdrs.bst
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
- arm64/modules/external/abseil-cpp/absl_log_internal_conditions_hdrs.bst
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
- arm64/headers/external/abseil-cpp/absl/log/internal.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_log_internal_conditions/linux_glibc_x86_64_static.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/log/internal/conditions.cc
  - external/abseil-cpp/absl/log/internal/check_op.cc
  - external/abseil-cpp/absl/log/internal/container_test.cc
  - external/abseil-cpp/absl/log/internal/fnmatch.cc
  - external/abseil-cpp/absl/log/internal/fnmatch_benchmark.cc
  - external/abseil-cpp/absl/log/internal/fnmatch_test.cc
  - external/abseil-cpp/absl/log/internal/globals.cc
  - external/abseil-cpp/absl/log/internal/log_format.cc
  - external/abseil-cpp/absl/log/internal/log_message.cc
  - external/abseil-cpp/absl/log/internal/log_sink_set.cc
  - external/abseil-cpp/absl/log/internal/nullguard.cc
  - external/abseil-cpp/absl/log/internal/proto.cc
  - external/abseil-cpp/absl/log/internal/stderr_log_sink_test.cc
  - external/abseil-cpp/absl/log/internal/structured_proto.cc
  - external/abseil-cpp/absl/log/internal/structured_proto_test.cc
  - external/abseil-cpp/absl/log/internal/test_actions.cc
  - external/abseil-cpp/absl/log/internal/test_helpers.cc
  - external/abseil-cpp/absl/log/internal/test_matchers.cc
  - external/abseil-cpp/absl/log/internal/vlog_config.cc
  - external/abseil-cpp/absl/log/internal/vlog_config_benchmark.cc

config:
  ninja-file: linux_glibc_x86_64_static.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_log_internal_conditions/linux_glibc_x86_64_static
