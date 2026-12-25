# The C library of the build machine, with all that the tools and programs of the build use

kind: import

sources:
- kind: aosp_git
  url: aosp:platform/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8
  track: android-17.0.0_r2
  ref: ba533267e53c2b8fff4e1188819a603b114849ab
  subdir: sysroot/usr/lib
  paths:
  - ld-*
  - lib*.so*
- kind: aosp_git
  url: aosp:platform/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8
  track: android-17.0.0_r2
  ref: ba533267e53c2b8fff4e1188819a603b114849ab
  subdir: x86_64-linux/lib64
  paths:
  - lib*.so*

config:
  # Where this build of the dynamic linker looks for libraries. /lib64, where
  # programs look for the dynamic linker, is a link in sources/sandbox-root.
  target: /lib/x86_64-linux-gnu
