kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/abseil-cpp/absl_base_log_severity_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_atomic_hook_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_config_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_core_headers_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_errno_saver_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/headers/external/abseil-cpp.bst
- arm64/modules/external/abseil-cpp/absl_base_config_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_core_headers_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_atomic_hook_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_errno_saver_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_log_severity_hdrs.bst
- arm64/headers/external/scudo/standalone/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/system/logging/liblog/include.bst
- arm64/headers/bionic/libc/system_properties/include.bst
- arm64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- arm64/modules/external/abseil-cpp/absl_base_raw_logging_internal_hdrs.bst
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
- arm64/headers/external/abseil-cpp/absl/base/internal.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_raw_logging_internal_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/internal/raw_logging.cc
  - external/abseil-cpp/absl/base/internal/atomic_hook_test.cc
  - external/abseil-cpp/absl/base/internal/atomic_hook_test_helper.cc
  - external/abseil-cpp/absl/base/internal/cmake_thread_test.cc
  - external/abseil-cpp/absl/base/internal/cycleclock.cc
  - external/abseil-cpp/absl/base/internal/endian_test.cc
  - external/abseil-cpp/absl/base/internal/errno_saver_test.cc
  - external/abseil-cpp/absl/base/internal/exception_safety_testing.cc
  - external/abseil-cpp/absl/base/internal/hardening_test.cc
  - external/abseil-cpp/absl/base/internal/iterator_traits_test.cc
  - external/abseil-cpp/absl/base/internal/low_level_alloc.cc
  - external/abseil-cpp/absl/base/internal/low_level_alloc_test.cc
  - external/abseil-cpp/absl/base/internal/nullability_traits_test.cc
  - external/abseil-cpp/absl/base/internal/poison.cc
  - external/abseil-cpp/absl/base/internal/poison_test.cc
  - external/abseil-cpp/absl/base/internal/scoped_set_env.cc
  - external/abseil-cpp/absl/base/internal/scoped_set_env_test.cc
  - external/abseil-cpp/absl/base/internal/spinlock.cc
  - external/abseil-cpp/absl/base/internal/spinlock_benchmark.cc
  - external/abseil-cpp/absl/base/internal/spinlock_wait.cc
  - external/abseil-cpp/absl/base/internal/strerror.cc
  - external/abseil-cpp/absl/base/internal/strerror_benchmark.cc
  - external/abseil-cpp/absl/base/internal/strerror_test.cc
  - external/abseil-cpp/absl/base/internal/sysinfo.cc
  - external/abseil-cpp/absl/base/internal/sysinfo_test.cc
  - external/abseil-cpp/absl/base/internal/thread_identity.cc
  - external/abseil-cpp/absl/base/internal/thread_identity_benchmark.cc
  - external/abseil-cpp/absl/base/internal/thread_identity_test.cc
  - external/abseil-cpp/absl/base/internal/tracing.cc
  - external/abseil-cpp/absl/base/internal/tracing_strong_test.cc
  - external/abseil-cpp/absl/base/internal/tracing_weak_test.cc
  - external/abseil-cpp/absl/base/internal/unique_small_name_test.cc
  - external/abseil-cpp/absl/base/internal/unscaledcycleclock.cc

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_raw_logging_internal_notls/android_arm64_armv8-a_cortex-a53_static_apex10000
