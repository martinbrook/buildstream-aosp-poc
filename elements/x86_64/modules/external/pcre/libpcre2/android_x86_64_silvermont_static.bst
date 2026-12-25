kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- x86_64/headers/external/pcre/include.bst
- x86_64/headers/external/pcre.bst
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
- x86_64/headers/external/pcre/src.bst

sources:
- kind: local
  path: elements/x86_64/modules/external/pcre/libpcre2/android_x86_64_silvermont_static.ninja
- kind: aosp_tree
  files:
  - external/pcre/src/pcre2_auto_possess.c
  - external/pcre/src/pcre2_chartables.c
  - external/pcre/src/pcre2_chartables.c.dist
  - external/pcre/src/pcre2_chkdint.c
  - external/pcre/src/pcre2_compile.c
  - external/pcre/src/pcre2_compile_class.c
  - external/pcre/src/pcre2_config.c
  - external/pcre/src/pcre2_context.c
  - external/pcre/src/pcre2_convert.c
  - external/pcre/src/pcre2_dfa_match.c
  - external/pcre/src/pcre2_error.c
  - external/pcre/src/pcre2_extuni.c
  - external/pcre/src/pcre2_find_bracket.c
  - external/pcre/src/pcre2_jit_compile.c
  - external/pcre/src/pcre2_maketables.c
  - external/pcre/src/pcre2_match_data.c
  - external/pcre/src/pcre2_match.c
  - external/pcre/src/pcre2_newline.c
  - external/pcre/src/pcre2_ord2utf.c
  - external/pcre/src/pcre2_pattern_info.c
  - external/pcre/src/pcre2_script_run.c
  - external/pcre/src/pcre2_serialize.c
  - external/pcre/src/pcre2_string_utils.c
  - external/pcre/src/pcre2_study.c
  - external/pcre/src/pcre2_substitute.c
  - external/pcre/src/pcre2_substring.c
  - external/pcre/src/pcre2_tables.c
  - external/pcre/src/pcre2_ucd.c
  - external/pcre/src/pcre2_valid_utf.c
  - external/pcre/src/pcre2_xclass.c
  - external/pcre/src/pcre2_dftables.c
  - external/pcre/src/pcre2_fuzzsupport.c
  - external/pcre/src/pcre2_jit_match.c
  - external/pcre/src/pcre2_jit_misc.c
  - external/pcre/src/pcre2_jit_test.c
  - external/pcre/src/pcre2_printint.c
  - external/pcre/src/pcre2_ucptables.c
  - external/pcre/src/pcre2demo.c
  - external/pcre/src/pcre2grep.c
  - external/pcre/src/pcre2posix.c
  - external/pcre/src/pcre2posix_test.c
  - external/pcre/src/pcre2test.c
  - external/pcre/src/pcre2.h.generic

config:
  ninja-file: android_x86_64_silvermont_static.ninja
  output: out/soong/.intermediates/external/pcre/libpcre2/android_x86_64_silvermont_static
