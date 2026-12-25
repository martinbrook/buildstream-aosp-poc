kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/go-tools.bst
- x86_64/modules/examples/libgreet/android_x86_64_silvermont_shared.bst
- x86_64/modules/prebuilts/clang/host/linux-x86/libc++/android_x86_64_silvermont_shared.bst
- x86_64/modules/bionic/libc/libc/android_x86_64_silvermont_shared_current.bst
- x86_64/modules/bionic/libm/libm/android_x86_64_silvermont_shared_current.bst
- x86_64/modules/bionic/libdl/libdl/android_x86_64_silvermont_shared_current.bst
- x86_64/modules/bionic/libc/crtbegin_dynamic/android_x86_64_silvermont.bst
- x86_64/modules/bionic/libc/crtend_android/android_x86_64_silvermont.bst
- x86_64/headers/examples.bst
- x86_64/headers/examples/libgreet.bst
- x86_64/headers/external/scudo/standalone/include.bst
- x86_64/headers/bionic/libc/async_safe/include.bst
- x86_64/headers/system/logging/liblog/include.bst
- x86_64/headers/bionic/libc/system_properties/include.bst
- x86_64/headers/system/core/property_service/libpropertyinfoparser/include.bst
- x86_64/headers/bionic/libc/include.bst
- x86_64/headers/bionic/libc/kernel/uapi/asm-x86.bst
- x86_64/headers/bionic/libc/kernel/uapi.bst
- x86_64/headers/bionic/libc/kernel/android/scsi.bst
- x86_64/headers/bionic/libc/kernel/android/uapi.bst
- x86_64/headers/system/core/include.bst
- x86_64/headers/system/core/libcutils/include/cutils.bst
- x86_64/headers/system/core/libsystem/include/system.bst
- x86_64/headers/system/core/libutils/include/utils.bst
- x86_64/headers/system/core/libutils/binder/include/utils.bst
- x86_64/headers/system/core/libcutils/include/private.bst
- x86_64/headers/system/media/audio/include.bst
- x86_64/headers/hardware/libhardware/include.bst
- x86_64/headers/hardware/libhardware/include_all/hardware.bst
- x86_64/headers/hardware/libhardware_legacy/include.bst
- x86_64/headers/hardware/ril/include.bst
- x86_64/headers/frameworks/native/include.bst
- x86_64/headers/frameworks/native/libs/binder/include/binder.bst
- x86_64/headers/frameworks/native/libs/gui/include/gui.bst
- x86_64/headers/frameworks/native/services/surfaceflinger/layerproto/include/layerproto.bst
- x86_64/headers/frameworks/native/headers/media_plugin/media.bst
- x86_64/headers/frameworks/native/libs/gui/include/private/gui.bst
- x86_64/headers/frameworks/native/libs/ui/include/ui.bst
- x86_64/headers/frameworks/native/opengl/include.bst
- x86_64/headers/frameworks/av/include.bst
- x86_64/headers/frameworks/av/media/libaudioprocessing/include/media.bst
- x86_64/headers/frameworks/av/media/libeffects/factory/include/media.bst
- x86_64/headers/frameworks/av/media/libmediaplayerservice/include.bst
- x86_64/headers/examples/greet-app.bst

sources:
- kind: local
  path: elements/x86_64/modules/examples/greet-app/android_x86_64_silvermont.ninja
- kind: local
  path: examples/greet-app/main.cpp
  directory: examples/greet-app
- kind: local
  path: examples/libgreet/greet.cpp
  directory: examples/libgreet

config:
  ninja-file: android_x86_64_silvermont.ninja
  output: out/soong/.intermediates/examples/greet-app/android_x86_64_silvermont
