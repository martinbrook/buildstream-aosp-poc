kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/headers/bionic/libc/dns/include.bst
- arm64/headers/bionic/libc/private.bst
- arm64/headers/bionic/libc/upstream-netbsd/lib/libc/include.bst
- arm64/headers/bionic/libc/upstream-netbsd/android/include.bst
- arm64/headers/bionic/libc/async_safe/include.bst
- arm64/headers/bionic/libc/platform.bst
- arm64/headers/system/core/libcutils/include.bst
- arm64/headers/bionic/libc.bst
- arm64/headers/system/logging/liblog/include.bst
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
- arm64/headers/bionic/libc/dns/nameser.bst
- arm64/headers/bionic/libc/dns/net.bst
- arm64/headers/bionic/libc/dns/resolv.bst
- arm64/headers/bionic/libc/upstream-netbsd/lib/libc/isc.bst

sources:
- kind: local
  path: elements/arm64/modules/bionic/libc/libc_dns/android_arm64_armv8-a_cortex-a53_static_afdo-libc_apex10000_sabi.ninja
- kind: aosp_tree
  files:
  - bionic/libc/dns/nameser/ns_name.c
  - bionic/libc/dns/nameser/ns_netint.c
  - bionic/libc/dns/nameser/ns_parse.c
  - bionic/libc/dns/nameser/ns_print.c
  - bionic/libc/dns/nameser/ns_samedomain.c
  - bionic/libc/dns/nameser/ns_ttl.c
  - bionic/libc/dns/net/getaddrinfo.c
  - bionic/libc/dns/net/gethnamaddr.c
  - bionic/libc/dns/net/getnameinfo.c
  - bionic/libc/dns/net/getservent.c
  - bionic/libc/dns/net/nsdispatch.c
  - bionic/libc/dns/net/sethostent.c
  - bionic/libc/dns/resolv/herror.c
  - bionic/libc/dns/resolv/res_cache.c
  - bionic/libc/dns/resolv/res_comp.c
  - bionic/libc/dns/resolv/res_data.cpp
  - bionic/libc/dns/resolv/res_debug.c
  - bionic/libc/dns/resolv/res_init.c
  - bionic/libc/dns/resolv/res_mkquery.c
  - bionic/libc/dns/resolv/res_query.c
  - bionic/libc/dns/resolv/res_send.c
  - bionic/libc/dns/resolv/res_state.c
  - bionic/libc/dns/resolv/res_stats.c
  - bionic/libc/upstream-netbsd/lib/libc/isc/ev_streams.c
  - bionic/libc/upstream-netbsd/lib/libc/isc/ev_timers.c
  - bionic/libc/arch-arm/cortex-a53/string/memcpy_base.S

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_afdo-libc_apex10000_sabi.ninja
  output: out/soong/.intermediates/bionic/libc/libc_dns/android_arm64_armv8-a_cortex-a53_static_afdo-libc_apex10000_sabi
