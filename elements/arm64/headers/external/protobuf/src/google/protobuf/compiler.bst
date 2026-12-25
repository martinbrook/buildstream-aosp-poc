kind: import

runtime-depends:
- arm64/headers/external/protobuf/src/google/protobuf/compiler/cpp.bst
- arm64/headers/external/protobuf/src/google/protobuf/compiler/csharp.bst
- arm64/headers/external/protobuf/src/google/protobuf/compiler/java.bst
- arm64/headers/external/protobuf/src/google/protobuf/compiler/kotlin.bst
- arm64/headers/external/protobuf/src/google/protobuf/compiler/objectivec.bst
- arm64/headers/external/protobuf/src/google/protobuf/compiler/php.bst
- arm64/headers/external/protobuf/src/google/protobuf/compiler/python.bst
- arm64/headers/external/protobuf/src/google/protobuf/compiler/ruby.bst
- arm64/headers/external/protobuf/src/google/protobuf/compiler/rust.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/protobuf/src/google/protobuf/compiler
  except:
  - external/protobuf/src/google/protobuf/compiler/cpp
  - external/protobuf/src/google/protobuf/compiler/csharp
  - external/protobuf/src/google/protobuf/compiler/java
  - external/protobuf/src/google/protobuf/compiler/kotlin
  - external/protobuf/src/google/protobuf/compiler/objectivec
  - external/protobuf/src/google/protobuf/compiler/php
  - external/protobuf/src/google/protobuf/compiler/python
  - external/protobuf/src/google/protobuf/compiler/ruby
  - external/protobuf/src/google/protobuf/compiler/rust
