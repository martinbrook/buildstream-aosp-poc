kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/abseil-cpp/absl_base_log_severity_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_raw_logging_internal_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_config_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_atomic_hook_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_core_headers_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_errno_saver_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/headers/external/abseil-cpp.bst
- arm64/modules/external/abseil-cpp/absl_base_config_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_core_headers_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_atomic_hook_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_errno_saver_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_log_severity_hdrs.bst
- arm64/modules/external/abseil-cpp/absl_base_raw_logging_internal_hdrs.bst
- arm64/headers/external/scudo/standalone/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/system/logging/liblog/include.bst
- arm64/headers/bionic/libc/system_properties/include.bst
- arm64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- arm64/modules/external/abseil-cpp/absl_base_throw_delegate_hdrs.bst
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
- arm64/headers/external/abseil-cpp/absl/base.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_base_throw_delegate_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
- kind: aosp_tree
  files:
  - external/abseil-cpp/absl/base/throw_delegate.cc
  - external/abseil-cpp/absl/base/attributes_test.cc
  - external/abseil-cpp/absl/base/bit_cast_test.cc
  - external/abseil-cpp/absl/base/c_header_test.c
  - external/abseil-cpp/absl/base/call_once_test.cc
  - external/abseil-cpp/absl/base/casts.cc
  - external/abseil-cpp/absl/base/casts_test.cc
  - external/abseil-cpp/absl/base/config_test.cc
  - external/abseil-cpp/absl/base/exception_safety_testing_test.cc
  - external/abseil-cpp/absl/base/fast_type_id_test.cc
  - external/abseil-cpp/absl/base/log_severity.cc
  - external/abseil-cpp/absl/base/log_severity_test.cc
  - external/abseil-cpp/absl/base/no_destructor_benchmark.cc
  - external/abseil-cpp/absl/base/no_destructor_test.cc
  - external/abseil-cpp/absl/base/nullability_default_nonnull_test.cc
  - external/abseil-cpp/absl/base/nullability_test.cc
  - external/abseil-cpp/absl/base/optimization_test.cc
  - external/abseil-cpp/absl/base/prefetch_test.cc
  - external/abseil-cpp/absl/base/raw_logging_test.cc
  - external/abseil-cpp/absl/base/spinlock_test_common.cc
  - external/abseil-cpp/absl/base/throw_delegate_test.cc

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_base_throw_delegate_notls/android_arm64_armv8-a_cortex-a53_static_apex10000
