# Tools of Soong that collect licences, written in Go

kind: script

build-depends:
- android-tools/base.bst
- android-tools/go.bst
- android-tools/licence-tools-sources.bst

environment:
  PATH: /aosp/prebuilts/build-tools/path/linux-x86

config:
  commands:
  - |
    export CGO_ENABLED=0 GO111MODULE=off GOTOOLCHAIN=local GOCACHE=/tmp/go-cache HOME=/tmp GOFLAGS=-trimpath
    export GOPATH=/tmp/go
    mkdir -p $GOPATH/src/android/soong/tools $GOPATH/src/github.com/google $GOPATH/src/google.golang.org
    ln -s /aosp/build/soong/compliance /aosp/build/soong/response $GOPATH/src/android/soong
    ln -s /aosp/build/make/tools/compliance $GOPATH/src/android/soong/tools
    ln -s /aosp/build/blueprint $GOPATH/src/github.com/google
    ln -s /aosp/external/golang-protobuf $GOPATH/src/google.golang.org/protobuf
    go=/aosp/prebuilts/go/linux-x86/bin/go
    bin=%{install-root}/aosp/out/host/linux-x86/bin
    mkdir -p $bin
    $go build -o $bin/build_license_metadata android/soong/compliance/build_license_metadata
    $go build -o $bin/htmlnotice android/soong/tools/compliance/cmd/htmlnotice
