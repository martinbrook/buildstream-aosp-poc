kind: script

build-depends:
- android-tools/base.bst
- android-tools/jdk.bst
- android-tools/jdwpgen-sources.bst

environment:
  PATH: /aosp/prebuilts/jdk/jdk25/linux-x86/bin:/aosp/prebuilts/build-tools/path/linux-x86

config:
  commands:
  - |
    cd /aosp/external/oj-libjdwp
    mkdir -p /tmp/classes
    javac -nowarn -d /tmp/classes make/src/classes/build/tools/jdwpgen/*.java
    out=%{install-root}/aosp/out/host/linux-x86
    mkdir -p $out/bin $out/framework
    jar cfm $out/framework/jdwpgen.jar etc/manifest.txt -C /tmp/classes .
    cat > $out/bin/jdwpgen <<'END'
    #!/bin/sh
    exec prebuilts/jdk/jdk25/linux-x86/bin/java -jar out/host/linux-x86/framework/jdwpgen.jar "$@"
    END
    chmod +x $out/bin/jdwpgen
