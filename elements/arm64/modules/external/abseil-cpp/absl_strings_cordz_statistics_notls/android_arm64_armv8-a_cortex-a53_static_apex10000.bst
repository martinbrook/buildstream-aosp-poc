kind: aosp_ninja

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- arm64/modules/external/abseil-cpp/absl_strings_cordz_update_tracker_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst
- arm64/modules/external/abseil-cpp/absl_base_config_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.bst

sources:
- kind: local
  path: elements/arm64/modules/external/abseil-cpp/absl_strings_cordz_statistics_notls/android_arm64_armv8-a_cortex-a53_static_apex10000.ninja

config:
  ninja-file: android_arm64_armv8-a_cortex-a53_static_apex10000.ninja
  output: out/soong/.intermediates/external/abseil-cpp/absl_strings_cordz_statistics_notls/android_arm64_armv8-a_cortex-a53_static_apex10000
