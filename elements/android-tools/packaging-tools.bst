# Tools of Soong for packages and images, written in Go

kind: script

build-depends:
- android-tools/base.bst
- android-tools/go.bst
- android-tools/packaging-tools-sources.bst

environment:
  PATH: /aosp/prebuilts/build-tools/path/linux-x86

config:
  commands:
  - |
    export CGO_ENABLED=0 GO111MODULE=off GOTOOLCHAIN=local GOCACHE=/tmp/go-cache HOME=/tmp GOFLAGS=-trimpath
    export GOPATH=/tmp/go
    mkdir -p $GOPATH/src/android $GOPATH/src/github.com/google
    ln -s /aosp/build/soong $GOPATH/src/android/soong
    go=/aosp/prebuilts/go/linux-x86/bin/go
    bin=%{install-root}/aosp/out/host/linux-x86/bin
    mkdir -p $bin
    $go build -o $bin/kernel_modules_builder android/soong/kernel/kernel_modules_builder
