kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/bionic/libc/async_safe/libasync_safe/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/system/core/libcutils/libcutils_sockets/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/system/core/libcutils/libcutils/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/fmtlib/fmtlib/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/system/libbase/libbase/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/headers/system/core/debuggerd/tombstoned/include.bst
- arm64/headers/system/core/debuggerd/include.bst
- arm64/headers/system/core/debuggerd.bst
- arm64/headers/system/core/debuggerd/common/include.bst
- arm64/headers/bionic/libc/platform.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/system/logging/liblog/include.bst
- arm64/headers/system/core/libcutils/include.bst
- arm64/headers/system/core/libprocessgroup/include.bst
- arm64/headers/system/libbase/include.bst
- arm64/headers/external/fmtlib/include.bst
- arm64/headers/external/scudo/standalone/include.bst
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
- arm64/headers/system/core/debuggerd/tombstoned.bst

sources:
- kind: local
  path: elements/arm64/modules/system/core/debuggerd/libtombstoned_client_static/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
- kind: aosp_tree
  files:
  - system/core/debuggerd/tombstoned/tombstoned_client.cpp
  - system/core/debuggerd/util.cpp
  - system/core/debuggerd/tombstoned/intercept_manager.cpp
  - system/core/debuggerd/tombstoned/tombstoned.cpp
  - system/core/debuggerd/crash_dump.cpp
  - system/core/debuggerd/crash_test.cpp
  - system/core/debuggerd/debuggerd.cpp
  - system/core/debuggerd/debuggerd_benchmark.cpp
  - system/core/debuggerd/debuggerd_test.cpp
  - system/core/debuggerd/pbtombstone.cpp
  - system/core/debuggerd/tombstone_handler.cpp
  - system/core/debuggerd/tombstone_symbolize.cpp

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/system/core/debuggerd/libtombstoned_client_static/android_arm64_armv8-a_cortex-a53_static_apex10000
