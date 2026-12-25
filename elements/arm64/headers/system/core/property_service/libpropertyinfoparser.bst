kind: import

runtime-depends:
- arm64/headers/system/core/property_service/libpropertyinfoparser/include.bst

sources:
- kind: aosp_tree
  directory: aosp
  headers:
  - system/core/property_service/libpropertyinfoparser
  except:
  - system/core/property_service/libpropertyinfoparser/include
