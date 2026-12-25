kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/system/logging/liblog.bst
- arm64/headers/system/libbase/include.bst
- arm64/headers/external/fmtlib/include.bst
- arm64/headers/system/core/libcutils/include.bst
- arm64/headers/system/core/libprocessgroup/include.bst
- arm64/headers/system/logging/liblog/include.bst
- arm64/headers/external/scudo/standalone/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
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
  path: elements/arm64/modules/system/logging/liblog/liblog_for_runtime_apex/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
- kind: aosp_tree
  files:
  - system/logging/liblog/log_event_list.cpp
  - system/logging/liblog/log_event_write.cpp
  - system/logging/liblog/logger_name.cpp
  - system/logging/liblog/logger_read.cpp
  - system/logging/liblog/logger_write.cpp
  - system/logging/liblog/logprint.cpp
  - system/logging/liblog/properties.cpp
  - system/logging/liblog/event_tag_map.cpp
  - system/logging/liblog/log_time.cpp
  - system/logging/liblog/pmsg_reader.cpp
  - system/logging/liblog/pmsg_writer.cpp
  - system/logging/liblog/logd_reader.cpp
  - system/logging/liblog/logd_writer.cpp

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/system/logging/liblog/liblog_for_runtime_apex/android_arm64_armv8-a_cortex-a53_static_apex10000
