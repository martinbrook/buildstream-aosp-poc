kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst
- arm64/modules/prebuilts/clang/host/linux-x86/libc++/android_arm64_armv8-a_cortex-a53_shared.bst
- arm64/modules/bionic/libc/libc/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libm/libm/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libdl/libdl/android_arm64_armv8-a_cortex-a53_shared_current.bst
- arm64/modules/bionic/libc/crtbegin_so/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/bionic/libc/crtend_so/android_arm64_armv8-a_cortex-a53.bst
- arm64/modules/bionic/libc/crt_pad_segment/android_arm64_armv8-a_cortex-a53.bst
- arm64/headers/examples/libgreet.bst
- arm64/headers/examples.bst
- arm64/headers/external/scudo/standalone/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/system/logging/liblog/include.bst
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

sources:
- kind: local
  path: elements/arm64/modules/examples/libgreet/android_arm64_armv8-a_cortex-a53_shared.ninja
- kind: local
  path: examples/libgreet/greet.cpp
  directory: examples/libgreet

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_shared.ninja
  output: out/soong/.intermediates/examples/libgreet/android_arm64_armv8-a_cortex-a53_shared
