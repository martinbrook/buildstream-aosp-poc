# Java for the build machine. It asks for glibc 2.18 because of a single function, which this adds

kind: script

build-depends:
- android-tools/base.bst
- android-tools/clang.bst
- android-tools/jdk-prebuilt.bst

environment:
  PATH: /aosp/prebuilts/build-tools/path/linux-x86

variables:
  jdk: prebuilts/jdk/jdk25/linux-x86

config:
  commands:
  - |
    out=%{install-root}/aosp/%{jdk}
    mkdir -p $(dirname $out)
    cp -a /aosp/%{jdk} $out
    cd /aosp
    python3 /tools/weak_version.py $out/lib/server/libjvm.so GLIBC_2.18
    prebuilts/clang/host/linux-x86/clang-r596125/bin/clang -O2 -fPIC -shared -nostdlib -fuse-ld=lld \
      -o $out/lib/thread_atexit.so /tools/thread_atexit.c
    for program in $out/bin/*; do
      mv $program $program.bin
      cat > $program <<'END'
    #!/bin/sh
    LD_PRELOAD=$(dirname "$(readlink -f "$0")")/../lib/thread_atexit.so${LD_PRELOAD:+:$LD_PRELOAD} exec "$(readlink -f "$0")".bin "$@"
    END
      chmod +x $program
    done
