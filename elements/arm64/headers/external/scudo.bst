kind: import

runtime-depends:
- arm64/headers/external/scudo/config.bst
- arm64/headers/external/scudo/standalone.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/scudo
  except:
  - external/scudo/config
  - external/scudo/standalone
