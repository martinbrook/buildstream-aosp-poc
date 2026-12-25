kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- arm64/headers/system/core/property_service/libpropertyinfoparser.bst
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

sources:
- kind: local
  path: elements/arm64/modules/system/core/property_service/libpropertyinfoparser/libpropertyinfoparser/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja
- kind: aosp_tree
  files:
  - system/core/property_service/libpropertyinfoparser/property_info_parser.cpp

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi.ninja
  output: out/soong/.intermediates/system/core/property_service/libpropertyinfoparser/libpropertyinfoparser/android_arm64_armv8-a_cortex-a53_static_afdo-libc_lto-none_apex10000_sabi
