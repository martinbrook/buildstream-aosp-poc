"""The commands behind the rules for Java modules, as in the package java of Soong.

What Soong does so that Ninja can skip steps, such as leaving equal files alone, is left out.
"""

import re
from typing import Dict, List, Optional, Tuple

from .cc_actions import Action, unique
from .cc_flags import shell_escape
from .generators import HOST_OUT, JDK, Step, Unsupported

BIN, FRAMEWORK = f"{HOST_OUT}/bin", f"{HOST_OUT}/framework"
JAVA_PATH = f"PATH={JDK}/bin:$$PATH"
KOTLINC = "external/kotlinc"
BUSYBOX = "prebuilts/bazel/common/android_tools/android_tools/all_android_tools_deploy.jar"
RRO_MANIFEST = "build/make/tools/generate-enforce-rro-android-manifest.py"

VM = '%sXX:OnError="cat hs_err_pid%%p.log" %sXX:CICompilerCount=6 %sXX:+UseDynamicNumberOfGCThreads'
JAVA_VM, JAVAC_VM, DEXER_VM = (VM % ((prefix,) * 3) for prefix in ("-", "-J-", "-J"))
JAVA = f"{JDK}/bin/java {JAVA_VM}"
JDK_OPTIONS = ('-Xmaxerrs 9999999 -encoding UTF-8 -sourcepath "" -g -XDskipDuplicateBridges=true '
               "-XDstringConcat=inline -XDturbine.noMethodParameters")
DEXER_OPTIONS = ("-JDcom.android.tools.r8.emitRecordAnnotationsInDex "
                 f"-JDcom.android.tools.r8.emitPermittedSubclassesAnnotationsInDex {DEXER_VM}")
D8_OPTIONS = f"-JXmx4096M -JXX:+TieredCompilation -JXX:TieredStopAtLevel=1 {DEXER_OPTIONS}"
R8_OPTIONS = f"-JXmx4096M {DEXER_OPTIONS}"
KOTLIN_VM = ("-J--add-opens=java.base/java.util=ALL-UNNAMED -J--enable-native-access=ALL-UNNAMED "
             "-J--sun-misc-unsafe-memory-access=allow -Xannotation-default-target=first-only")
KAPT_VM = " ".join([f"-J--add-exports=jdk.compiler/com.sun.tools.javac.{p}=ALL-UNNAMED" for p in ("file", "tree", "main")]
                   + ["-J--add-opens=java.base/sun.net.www.protocol.jar=ALL-UNNAMED"])
KSP_OUTPUTS = ("java", "caches", "classes", "kotlin", "resources")
KAPT = "-P plugin:org.jetbrains.kotlin.kapt3"

UNPACK_KOTLIN = f'mkdir -p $srcJarDir && {BIN}/zipsync -d $srcJarDir -l $srcJarDir/list -f "*.java" -f "*.kt" $srcJars'
PACK_DEX = (
    f'{BIN}/soong_zip $zipFlags -o $outDir/classes.dex.jar -C $outDir -f "$outDir/classes*.dex" && '
    f'{BIN}/merge_zips -D -stripFile "**/*.class" $mergeZipsFlags $out $outDir/classes.dex.jar $in && '
    "rm -f $outDir/classes*.dex $outDir/classes.dex.jar")
LINK = (f"{BIN}/aapt2 link -o $out $flags --proguard $proguardOptions --output-text-symbols $rTxt $inFlags")

# The command of each rule, and what goes into its response file. $in and $out are as in Ninja, but $outs are all files
RULES: Dict[str, Tuple[str, Optional[str]]] = {
    "Cp": ("rm -f $out && cp $in $out", None),
    "MergeZips": (f"{BIN}/merge_zips -s $out $in", None),
    "aapt2Compile": (f"{BIN}/aapt2 compile -o $outDir $cFlags $in", None),
    "aapt2CompileZip": (f"{BIN}/zipsync -d $resZipDir $zipSyncFlags $in && "
                        f"{BIN}/aapt2 compile -o $out $cFlags --dir $resZipDir && rm -r $resZipDir", None),
    "aapt2Convert": (f"{BIN}/aapt2 convert $flags --output-format $format $in -o $out", None),
    "aapt2ExtractExtraPackages": (f"{BIN}/extract_jar_packages -i $in -o $out --prefix '--extra-packages '", None),
    "aapt2Link": (LINK, None),
    "aapt2LinkAndGen": (f"rm -rf $aapt2GenDir && {LINK} --java $aapt2GenDir && "
                        f"{BIN}/soong_zip -write_if_changed -jar -o $aapt2GenJar -C $aapt2GenDir -D $aapt2GenDir && "
                        "rm -rf $aapt2GenDir", None),
    "buildAAR": ("rm -rf $outDir && mkdir -p $outDir && cp $manifest $outDir/AndroidManifest.xml && "
                 "cp $classesJar $outDir/classes.jar && cp $rTxt $outDir/R.txt && "
                 f"{BIN}/soong_zip -jar -o $out -C $outDir -D $outDir", None),
    "buildBundleModule": (f"{BIN}/merge_zips $out $in", None),
    "bundleMungeDexJar": (f'{BIN}/zip2zip -i $in -o $out "classes*.dex:dex/" && '
                          f'{BIN}/zip2zip -i $in -o $resJar -x "classes*.dex" "**/*:root/"', None),
    "bundleMungePackage": (f"{BIN}/zip2zip -i $in -o $out AndroidManifest.xml:manifest/AndroidManifest.xml "
                           'resources.pb "res/**/*" "assets/**/*"', None),
    "combineJar": (f"{BIN}/merge_zips --ignore-duplicates -j $jarArgs $out $in", None),
    "combineJarRsp": (f"{BIN}/merge_zips --ignore-duplicates -j $jarArgs $out @$out.rsp", "$in"),
    "convertImplementationJarToHeaderJar": (f"{BIN}/zip2zip -i $in -o $out -x 'META-INF/services/**/*'", None),
    "d8": (f"rm -rf $outDir && mkdir -p $outDir && {JAVA_PATH} {BIN}/d8 {D8_OPTIONS} $d8Flags --output $outDir "
           f"--no-dex-input-jar $in && {PACK_DEX}", None),
    "extractAssets": (f'{BIN}/zip2zip -i $in -o $out "assets/**/*"', None),
    "extractJNI": (f"rm -rf $out && touch $out && {BIN}/zipsync -d $outDir $in && "
                   "jni_files=$$(find $outDir/jni/$archString -type f) && "
                   f"{BIN}/soong_zip -o $out -L 0 -P 'lib/$archString' -C $outDir/jni/$archString "
                   '$$(echo $$jni_files | xargs -n1 printf " -f %s") && rm -r $outDir', None),
    "extractR8Rules": (f"{JAVA_PATH} {BIN}/extract-r8-rules --rules-output $out --include-origin-comments $in", None),
    "gatherReleasedFlaggedApisRule": (
        f"{BIN}/aconfig dump-cache --dedup --format=protobuf --out $out @$out.rsp $filter_args", "$flags_path"),
    "generateMetalavaFlagConfigRule": (f"{BIN}/aconfig-to-metalava-flags $args $in > $out", None),
    "generate_overlay_manifest": (f"python3 {RRO_MANIFEST} --package-info $in --partition $partition "
                                  "--priority $priority -o $out", None),
    "hiddenAPIGenerateCSV": (f"{JAVA_PATH} {BIN}/class2nonsdklist --stub-api-flags $stubAPIFlags $in $outFlag $out", None),
    "hiddenAPIGenerateIndex": (f"{BIN}/merge_csv --zip_input --key_field signature --output=$out $in", None),
    "hiddenAPIEncodeDex": (
        f'rm -rf $tmpDir && mkdir -p $tmpDir/dex-output && {BIN}/zipsync -d $tmpDir/dex-input -f "classes*.dex" $in && '
        "for f in $$(find $tmpDir/dex-input -maxdepth 1 -name 'classes*.dex' | sort); do "
        'echo "--input-dex=$$f"; echo "--output-dex=$tmpDir/dex-output/$$(basename $$f)"; '
        f"done | xargs {BIN}/hiddenapi encode --api-flags=$flagsCsv $hiddenapiFlags && "
        f'{BIN}/soong_zip $soongZipFlags -o $tmpDir/dex.jar -C $tmpDir/dex-output -f "$tmpDir/dex-output/classes*.dex" && '
        f'{BIN}/merge_zips -j -D -zipToNotStrip $tmpDir/dex.jar -stripFile "classes*.dex" -stripFile "**/*.uau" '
        "$out $tmpDir/dex.jar $in && rm -r $tmpDir", None),
    "jar": (f"{BIN}/soong_zip -jar -o $out @$out.rsp", "$jarArgs"),
    "jarjar": (f"{JAVA} -DremoveAndroidCompatAnnotations=true -jar {FRAMEWORK}/jarjar.jar process $rulesFile $in $out "
               "$total_shards $shard_index && [ -e $out ]", None),
    "jarsTosystemModules": (
        f"rm -rf $baseOutDir $workDir && mkdir -p $baseOutDir $workDir/jmod && "
        "build/soong/scripts/jars-to-module-info-java.sh java.base $in > $workDir/module-info.java && "
        f"{JDK}/bin/javac --system=none --patch-module=java.base=$classpath $workDir/module-info.java && "
        f"{BIN}/soong_zip -jar -o $workDir/classes.jar -C $workDir -f $workDir/module-info.class && "
        f"{BIN}/merge_zips -j $workDir/module.jar $workDir/classes.jar $in && "
        f"{JDK}/bin/jmod create --module-version 25 --target-platform LINUX-OTHER --class-path $workDir/module.jar "
        f"$workDir/jmod/java.base.jmod && {JDK}/bin/jlink --module-path $workDir/jmod --add-modules java.base "
        "--output $outDir --disable-plugin system-modules && rm -rf $workDir/* && touch $workDirStamp $baseOutDirStamp && "
        f"cp {JDK}/lib/jrt-fs.jar $outDir/lib/", None),
    "java_aconfig_library": (
        f"rm -rf $out.tmp && mkdir -p $out.tmp && {BIN}/aconfig create-java-lib --mode $mode "
        "--allow-impl-interface-removal $allow_impl_interface_removal --package $package --cache $in --out $out.tmp && "
        f"{BIN}/soong_zip -write_if_changed -jar -o $out -C $out.tmp -D $out.tmp && rm -rf $out.tmp", None),
    "javac": (
        "rm -rf $outDir $annoDir $srcJarDir && mkdir -p $outDir $annoDir $srcJarDir && "
        f'{BIN}/zipsync -d $srcJarDir -l $srcJarDir/list -f "*.java" $srcJars && '
        f'{BIN}/zipsync -d $annoDir -l $annoDir/list -f "*.java" $genAnnoSrcJars && '
        "(if [ -s $srcJarDir/list ] || [ -s $out.rsp ] || [ -s $annoDir/list ]; then "
        f"{JDK}/bin/javac -J-Xmx4096M {JAVAC_VM} -J-XX:+TieredCompilation -J-XX:TieredStopAtLevel=1 {JDK_OPTIONS} "
        "$processorpath $processor $javacFlags $bootClasspath $classpath -source $javaVersion -target $javaVersion "
        "-d $outDir -s $annoDir @$out.rsp @$srcJarDir/list @$annoDir/list; fi) && "
        f"{BIN}/soong_zip -jar -o $annoSrcJar -C $annoDir -D $annoDir && "
        f"{BIN}/soong_zip -jar -o $out -C $outDir -D $outDir && rm -rf $srcJarDir $outDir $annoDir && "
        'for f in $processorOutputs; do touch "$$f"; done', "$in"),
    "javac-split-srcJars": (f'{BIN}/split_zips -i $out.rsp -f "*.java" $outs', "$in"),
    "jetifier": (f"{JAVA} -jar {FRAMEWORK}/jetifier.jar -l error -o $out -i $in -t epoch", None),
    "kaptStubs": (
        f"rm -rf $srcJarDir $kotlinBuildFile $kaptDir && mkdir -p $kaptDir/sources $kaptDir/classes && {UNPACK_KOTLIN} && "
        f'{BIN}/gen-kotlin-build-file --classpath $classpath $friendPathsArg --name "$name" --srcs $out.rsp '
        "--srcs $srcJarDir/list $commonSrcFilesArg --out $kotlinBuildFile && "
        f"{JAVA_PATH} {KOTLINC}/bin/kotlinc {KAPT_VM} {KOTLIN_VM} -J-Xmx4096M $kotlincFlags "
        f"-Xplugin={KOTLINC}/lib/kotlin-annotation-processing.jar {KAPT}:sources=$kaptDir/sources "
        f"{KAPT}:classes=$kaptDir/classes {KAPT}:stubs=$kaptDir/stubs {KAPT}:correctErrorTypes=true {KAPT}:aptMode=stubs "
        f"{KAPT}:javacArguments=$encodedJavacFlags $kaptProcessorPath $kaptProcessor -Xbuild-file=$kotlinBuildFile && "
        f"{BIN}/soong_zip -jar -write_if_changed -o $out -C $kaptDir/stubs -D $kaptDir/stubs && rm -rf $srcJarDir", "$in"),
    "kotlinc": (
        "rm -rf $classesDir $headerClassesDir $srcJarDir $kotlinBuildFile $emptyDir && "
        f"mkdir -p $classesDir $headerClassesDir $emptyDir && {UNPACK_KOTLIN} && "
        f'{BIN}/gen-kotlin-build-file --classpath $classpath $friendPathsArg --name "$name" --out_dir $classesDir '
        "--srcs $out.rsp --srcs $srcJarDir/list $commonSrcFilesArg --out $kotlinBuildFile && "
        f"{JAVA_PATH} {KOTLINC}/bin/kotlinc {KOTLIN_VM} -J-Xmx8192M $kotlincFlags -jvm-target $kotlinJvmTarget "
        "$composePluginFlag $kotlincPluginFlags -Xbuild-file=$kotlinBuildFile -kotlin-home $emptyDir "
        f"-Xplugin={KOTLINC}/lib/jvm-abi-gen.jar -P plugin:org.jetbrains.kotlin.jvm.abi:outputDir=$headerClassesDir && "
        f"{BIN}/soong_zip -jar $jarArgs -o $out -C $classesDir -D $classesDir -write_if_changed && "
        f"{BIN}/soong_zip -jar $jarArgs -o $headerJar -C $headerClassesDir -D $headerClassesDir -write_if_changed && "
        "rm -rf $srcJarDir $classesDir $headerClassesDir $emptyDir", "$in"),
    "ksp": (
        f"rm -rf $srcJarDir $kspDir/out && mkdir -p {' '.join(f'$kspDir/out/{d}' for d in KSP_OUTPUTS)} && {UNPACK_KOTLIN} && "
        f"{JAVA_PATH} {BIN}/kotlin-ksp-client -jvm-target=$kotlinJvmTarget -project-base-dir=. -module-name=$name "
        "-source-roots=@$out.rsp:@$srcJarDir/list -src-jars-dir=$srcJarDir -libraries=@$classpath -friends=$friendArg "
        "-common-src-roots=$commonSrcRootArg -output-base-dir=$kspDir/out -java-output-dir=$kspDir/out/java "
        "-caches-dir=$kspDir/out/caches -class-output-dir=$kspDir/out/classes -kotlin-output-dir=$kspDir/out/kotlin "
        "-resource-output-dir=$kspDir/out/resources -language-version=2.2 -api-version=2.2 "
        "-processor-options=$processorOptions $kspProcessorPath && "
        + "".join(f"{BIN}/soong_zip -jar -write_if_changed -o ${name} -C $kspDir/out/{d} -D $kspDir/out/{d} && "
                  for name, d in (("out", "java"), ("kotlinSrcJarOutputFile", "kotlin"),
                                  ("resJarOutputFile", "resources"), ("classJarOutputFile", "classes")))
        + "rm -rf $kspDir/out $srcJarDir", "$in"),
    "logtags": (f"{BIN}/java-event-log-tags -o $out $in", None),
    "manifestFixer": (f"{BIN}/manifest_fixer $args $in $out", None),
    "manifestMerger": (f"{JAVA_PATH} {BIN}/manifest-merger $args --main $in $libs --out $out", None),
    "mergeAssets": (f"{BIN}/merge_zips $out $in", None),
    "merge_zips": (f"{BIN}/merge_zips $out $in", None),
    "packageCheck": (f"{BIN}/package_check $in $packages && touch $out", None),
    "r8": (
        "rm -rf $outDir $outUsageDir && mkdir -p $outDir $$(dirname $outUsage $outDepfile) && "
        f"{JAVA_PATH} {BIN}/r8 {R8_OPTIONS} $r8Flags -injars $in --output $outDir --no-data-resources "
        "-printmapping $outDict -printconfiguration $outConfig -printusage $outUsage --deps-file $outDepfile && "
        "touch $outDict $outConfig $outUsage && "
        f"{BIN}/soong_zip -o $outUsageZip -C $outUsageDir -f $outUsage && rm -rf $outUsageDir && {PACK_DEX}", None),
    "resourceProcessorBusyBox": (
        f"{JDK}/bin/java --sun-misc-unsafe-memory-access=allow -cp {BUSYBOX} "
        "com.google.devtools.build.android.ResourceProcessorBusyBox --tool=GENERATE_BINARY_R -- @$out.rsp",
        "--primaryRTxt $rTxt --primaryManifest $manifest --classJarOutput $out $args"),
    "signapk": (f"rm -f $out && {JAVA} --enable-native-access=ALL-UNNAMED -Djava.library.path={HOST_OUT}/lib64 "
                f"-jar {FRAMEWORK}/signapk.jar $flags $certificates $in $out", None),
    "traceReferences": (f"{JAVA_PATH} {BIN}/tracereferences --map-diagnostics:MissingDefinitionsDiagnostic error none "
                        "--keep-rules --output $out --target $in $sources $libs", None),
    "turbine": (
        # One source in each line
        f"tr ' ' '\\n' < $out.rsp > $out.sources.rsp && "
        f"{JAVA} -jar {FRAMEWORK}/turbine.jar $outputFlags --sources @$out.sources.rsp --javacopts {JDK_OPTIONS} $javacFlags "
        "-source $javaVersion -target $javaVersion -- $turbineFlags && for o in $outputs; do mv $$o.tmp $$o; done", "$in"),
    "uncompress-dex": (
        "if (zipinfo $in '*.dex' 2>/dev/null | grep -v ' stor ' >/dev/null); then "
        f"{BIN}/zip2zip -i $in -o $out -0 'classes*.dex'; else cp -f $in $out; fi", None),
    "uncompress-embedded-jni-libs": (
        "if (zipinfo $in 'lib/*.so' 2>/dev/null | grep -v ' stor ' >/dev/null); then "
        f"{BIN}/zip2zip -i $in -o $out -0 'lib/**/*.so'; else cp -f $in $out; fi", None),
    "unzipAAR": (
        f"{BIN}/zipsync -d $outDir $in && rm -rf $outDir/res && touch $outs && "
        f"{BIN}/zip2zip -i $in -o $assetsPackage 'assets/**/*' && {BIN}/merge_zips $combinedClassesJar "
        "$$(ls $outDir/classes.jar 2> /dev/null) $$(ls $outDir/libs/*.jar 2> /dev/null)", None),
    "writeCombinedProguardFlagsFileRule": (
        'rm -f $out && for f in $in; do echo && echo "# including $$f" && cat $$f; done > $out', None),
    "zip": (f"{BIN}/soong_zip -o $out @$out.rsp", "$jarArgs"),
    "zipalign": (f"if ! {BIN}/zipalign -c -p 4 $in > /dev/null; then {BIN}/zipalign -f -p 4 $in $out; "
                 "else cp -f $in $out; fi", None),
}
# Steps for files that no other module and no image needs, unless another step reads them: libraries for other build
# systems, parts of app bundles, and lists for checking APEXes that also run on Android 11, of which there are none. The
# list of the virt APEX can't be made.
UNUSED = {"aapt2Convert", "aapt2ExtractExtraPackages", "buildAAR", "buildBundleModule", "bundleMungeDexJar",
          "bundleMungePackage", "hiddenAPISignaturePatterns"}
# Tools with other files that they need, and those that are not made by the module of the same name
TOOL = re.compile(rf"(?<![\w./-]){HOST_OUT}/(?:bin|framework)/[\w.-]+")
FILE = re.compile(r"(?<![\w./-])(?:external/kotlinc|prebuilts/bazel|build/make/tools|build/soong/scripts)/[\w./-]+")
# Only writes a file about dependencies for Ninja
DEP_FIXER = re.compile(rf"{BIN}/dep_fixer \S+ && ")


def step_of(action: Action) -> Step:
    """The command that an action stands for."""
    values, outs = action.vars, action.outs
    if "command" in values:
        command, response = DEP_FIXER.sub("", values["command"]), None
        if f"{outs[0]}.rsp" in command or "response_file" in values:
            response = quote(action.ins)
        response_file = values.get("response_file", "")
        return Step(command, outs, list(action.ins) + action.implicits, response=response, response_file=response_file)
    if action.rule not in RULES:
        raise Unsupported(f"rule {action.rule}")
    known = {**values, "in": quote(action.ins), "out": shell_escape(outs[0]), "outs": quote(outs)}

    def expand(template: str) -> str:
        return re.sub(r"\$(?:(\$)|(\w+))", lambda m: m[1] or known.get(m[2], ""), template)

    command, response = RULES[action.rule]
    return Step(expand(command), outs, list(action.ins) + action.implicits,
                response=None if response is None else expand(response))


def quote(paths: List[str]) -> str:
    return " ".join(map(shell_escape, paths))


def tools_of(command: str) -> Tuple[List[str], List[str]]:
    """The programs that a command runs, by the names of their modules, and other files that it needs for that."""
    names = [re.sub(r"\.jar$", "", path.rpartition("/")[2]) for path in TOOL.findall(command)]
    files = FILE.findall(command)
    if f"{KOTLINC}/bin/kotlinc" in files:
        files.append(f"{KOTLINC}/lib")
    if f"{JDK}/" in command:
        files.append(f"{JDK}/bin/java")
    return unique(names), unique(files)
