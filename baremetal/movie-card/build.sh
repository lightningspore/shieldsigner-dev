#!/bin/sh
set -eu
cd "$(dirname "$0")"
sdk=${JC_HOME:?Set JC_HOME to Java Card SDK 3.0.3}
out=${1:?Provide an absolute output directory}
mkdir -p "$out/classes" "$out/tests"
javac -source 6 -target 6 -cp "$sdk/lib/api_classic.jar" -d "$out/classes" Movie.java
java -Djc.home="$sdk" -cp "$sdk/lib/*" com.sun.javacard.converter.Main \
    -classdir "$out/classes" -exportpath "$sdk/api_export_files" -d "$out" \
    -applet 0xF0:0x53:0x53:0x4D:0x56:0x01:0x01 shieldsigner.movie.Movie \
    shieldsigner.movie 0xF0:0x53:0x53:0x4D:0x56:0x01 1.0
javac -cp "$out/classes:${JCARDSIM:?Set JCARDSIM to jcardsim jar}" -d "$out/tests" Check.java
java -cp "$out/tests:$out/classes:$JCARDSIM" Check
