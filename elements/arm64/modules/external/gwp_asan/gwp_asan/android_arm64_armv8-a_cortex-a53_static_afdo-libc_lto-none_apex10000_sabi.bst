kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/external/gwp_asan.bst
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
- arm64/headers/external/gwp_asan/gwp_asan.bst
- arm64/headers/external/gwp_asan/gwp_asan/platform_specific.bst

sources:
- kind: local
  path: elements/arm64/modules/external/gwp_asan/gwp_asan/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja
- kind: aosp_tree
  files:
  - external/gwp_asan/gwp_asan/common.cpp
  - external/gwp_asan/gwp_asan/crash_handler.cpp
  - external/gwp_asan/gwp_asan/guarded_pool_allocator.cpp
  - external/gwp_asan/gwp_asan/platform_specific/common_posix.cpp
  - external/gwp_asan/gwp_asan/platform_specific/guarded_pool_allocator_posix.cpp
  - external/gwp_asan/gwp_asan/platform_specific/mutex_posix.cpp
  - external/gwp_asan/gwp_asan/platform_specific/utilities_posix.cpp
  - external/gwp_asan/gwp_asan/stack_trace_compressor.cpp
  - external/gwp_asan/gwp_asan/platform_specific/common_fuchsia.cpp
  - external/gwp_asan/gwp_asan/platform_specific/guarded_pool_allocator_fuchsia.cpp
  - external/gwp_asan/gwp_asan/platform_specific/mutex_fuchsia.cpp
  - external/gwp_asan/gwp_asan/platform_specific/utilities_fuchsia.cpp

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja
  output: out/soong/.intermediates/external/gwp_asan/gwp_asan/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi
