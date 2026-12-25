# Generates C++ and Java from XML schemas. Written by hand until programs in Java can be converted

kind: script

build-depends:
- android-tools/base.bst
- android-tools/jdk.bst
- android-tools/xsdc-sources.bst

environment:
  PATH: /aosp/prebuilts/jdk/jdk25/linux-x86/bin:/aosp/prebuilts/build-tools/path/linux-x86

config:
  commands:
  - |
    cd /aosp
    mkdir -p /tmp/classes
    javac -nowarn -d /tmp/classes -cp prebuilts/misc/common/commons-cli/commons-cli-1.2.jar \
      $(find system/tools/xsdc/src/main/java -name '*.java')
    (cd /tmp/classes; jar xf /aosp/prebuilts/misc/common/commons-cli/commons-cli-1.2.jar; rm -r META-INF)
    out=%{install-root}/aosp/out/host/linux-x86
    mkdir -p $out/bin $out/framework
    jar cfm $out/framework/xsdc.jar system/tools/xsdc/MANIFEST.MF -C /tmp/classes .
    printf '#!/bin/sh\nexec java -jar out/host/linux-x86/framework/xsdc.jar "$@"\n' > $out/bin/xsdc
    chmod +x $out/bin/xsdc
