# Tools of Soong for the archives of Java, written in Go

kind: script

build-depends:
- android-tools/base.bst
- android-tools/go.bst
- android-tools/zip-tools-sources.bst

environment:
  PATH: /aosp/prebuilts/build-tools/path/linux-x86

config:
  commands:
  - |
    export CGO_ENABLED=0 GO111MODULE=off GOTOOLCHAIN=local GOCACHE=/tmp/go-cache HOME=/tmp GOFLAGS=-trimpath
    export GOPATH=/tmp/go
    mkdir -p $GOPATH/src/android $GOPATH/src/github.com/google
    ln -s /aosp/build/soong $GOPATH/src/android/soong
    ln -s /aosp/build/blueprint $GOPATH/src/github.com/google/blueprint
    go=/aosp/prebuilts/go/linux-x86/bin/go
    bin=%{install-root}/aosp/out/host/linux-x86/bin
    mkdir -p $bin
    for tool in extract_jar_packages merge_zips package_check split_zips zip2zip zipsync; do
      $go build -o $bin/$tool android/soong/cmd/$tool
    done
    $go build -o $bin/soong_zip android/soong/zip/cmd
