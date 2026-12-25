# Tools of Soong that are written in Go

kind: script

build-depends:
- android-tools/base.bst
- android-tools/go.bst

environment:
  PATH: /aosp/prebuilts/build-tools/path/linux-x86

config:
  commands:
  - |
    cd /aosp/build/soong/cmd/strip
    export CGO_ENABLED=0 GO111MODULE=off GOTOOLCHAIN=local GOCACHE=/tmp/go-cache HOME=/tmp GOFLAGS=-trimpath
    mkdir -p %{install-root}/aosp/out/host/linux-x86/bin
    /aosp/prebuilts/go/linux-x86/bin/go build -o %{install-root}/aosp/out/host/linux-x86/bin/soong_strip main.go
