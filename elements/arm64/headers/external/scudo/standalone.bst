kind: import

runtime-depends:
- arm64/headers/external/scudo/standalone/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - external/scudo/standalone
  except:
  - external/scudo/standalone/include
