# What would go on the device: /system/bin and /system/lib64

kind: script

build-depends:
- android-tools/base.bst

(?):
- target_arch == "x86_64":
    build-depends:
      (>):
      - x86_64/device.bst
- target_arch == "arm64":
    build-depends:
      (>):
      - arm64/device.bst

(@):
- include/install.yml
