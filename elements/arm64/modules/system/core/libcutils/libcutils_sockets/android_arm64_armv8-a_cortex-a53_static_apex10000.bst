kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/system/core/libcutils/include.bst
- arm64/headers/system/core/libcutils.bst
- arm64/headers/system/libbase/include.bst
- arm64/headers/external/fmtlib/include.bst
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
  path: elements/arm64/modules/system/core/libcutils/libcutils_sockets/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
- kind: aosp_tree
  files:
  - system/core/libcutils/sockets.cpp
  - system/core/libcutils/android_get_control_file.cpp
  - system/core/libcutils/socket_inaddr_any_server_unix.cpp
  - system/core/libcutils/socket_local_client_unix.cpp
  - system/core/libcutils/socket_local_server_unix.cpp
  - system/core/libcutils/socket_network_client_unix.cpp
  - system/core/libcutils/sockets_utils.cpp
  - system/core/libcutils/sockets_unix.cpp
  - system/core/libcutils/android_get_control_file_test.cpp
  - system/core/libcutils/android_get_control_socket_test.cpp
  - system/core/libcutils/android_reboot.cpp
  - system/core/libcutils/ashmem-dev.cpp
  - system/core/libcutils/ashmem-host.cpp
  - system/core/libcutils/ashmem_base_test.cpp
  - system/core/libcutils/ashmem_test.cpp
  - system/core/libcutils/canned_fs_config.cpp
  - system/core/libcutils/config_utils.cpp
  - system/core/libcutils/fs.cpp
  - system/core/libcutils/fs_config.cpp
  - system/core/libcutils/fs_config_test.cpp
  - system/core/libcutils/hashmap.cpp
  - system/core/libcutils/iosched_policy.cpp
  - system/core/libcutils/klog.cpp
  - system/core/libcutils/load_file.cpp
  - system/core/libcutils/multiuser.cpp
  - system/core/libcutils/multiuser_test.cpp
  - system/core/libcutils/native_handle.cpp
  - system/core/libcutils/native_handle_test.cpp
  - system/core/libcutils/partition_utils.cpp
  - system/core/libcutils/properties.cpp
  - system/core/libcutils/properties_test.cpp
  - system/core/libcutils/qtaguid.cpp
  - system/core/libcutils/record_stream.cpp
  - system/core/libcutils/sched_policy_test.cpp
  - system/core/libcutils/socket_inaddr_any_server_windows.cpp
  - system/core/libcutils/socket_network_client_windows.cpp
  - system/core/libcutils/sockets_test.cpp
  - system/core/libcutils/sockets_windows.cpp
  - system/core/libcutils/str_parms.cpp
  - system/core/libcutils/str_parms_test.cpp
  - system/core/libcutils/strlcpy.c
  - system/core/libcutils/trace-container.cpp
  - system/core/libcutils/trace-dev.cpp
  - system/core/libcutils/trace-dev_test.cpp
  - system/core/libcutils/trace-host.cpp
  - system/core/libcutils/uevent.cpp

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/system/core/libcutils/libcutils_sockets/android_arm64_armv8-a_cortex-a53_static_apex10000
