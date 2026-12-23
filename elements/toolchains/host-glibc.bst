# The host C library that clang and the build tools are linked against

kind: import

sources:
- kind: aosp_git
  url: aosp:platform/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8
  track: android-17.0.0_r2
  ref: ba533267e53c2b8fff4e1188819a603b114849ab
  subdir: sysroot/usr/lib
  paths:
  - ld-*
  - libc-2.17.so
  - libc.so.6
  - libdl-2.17.so
  - libdl.so.2
  - libm-2.17.so
  - libm.so.6
  - libpthread-2.17.so
  - libpthread.so.0
  - librt-2.17.so
  - librt.so.1
  - libz.so.1*
- kind: aosp_git
  url: aosp:platform/prebuilts/gcc/linux-x86/host/x86_64-linux-glibc2.17-4.8
  track: android-17.0.0_r2
  ref: ba533267e53c2b8fff4e1188819a603b114849ab
  subdir: x86_64-linux/lib64
  paths:
  - libgcc_s.so.1

config:
  # Where this build of the dynamic linker looks for libraries. /lib64, where
  # programs look for the dynamic linker, is a link in sources/sandbox-root.
  target: /lib/x86_64-linux-gnu
