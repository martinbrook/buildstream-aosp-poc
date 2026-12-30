# Makes the sources with which a library starts and calls a program in a sandbox of LFI

kind: script

build-depends:
- android-tools/base.bst
- android-tools/go.bst
- android-tools/lfi-bind-sources.bst

environment:
  PATH: /aosp/prebuilts/build-tools/path/linux-x86

config:
  commands:
  - |
    export CGO_ENABLED=0 GO111MODULE=off GOTOOLCHAIN=local GOCACHE=/tmp/go-cache HOME=/tmp GOFLAGS=-trimpath
    export GOPATH=/tmp/go
    mkdir -p $GOPATH/src
    ln -s /aosp/external/lfi/lfi-bind $GOPATH/src/lfi-bind
    bin=%{install-root}/aosp/out/host/linux-x86/bin
    mkdir -p $bin
    /aosp/prebuilts/go/linux-x86/bin/go build -o $bin/lfi-bind lfi-bind
