#!/bin/sh
# Builds the Blender of this repository: blender/ (v5.2.5 with the AI changes) into build_ai/.
#
#   source-build/build.sh               libraries if missing, configure, build
#   source-build/build.sh --libs        only fetch the precompiled libraries
#   source-build/build.sh --configure   libraries and CMake configure, no compile
#   source-build/build.sh --slim        slim build: blender_ai_slim.cmake (idea 219)
#   source-build/build.sh -DWITH_X=OFF  further arguments go to CMake
#
# Needs git with git-lfs, CMake, Ninja and a C++ compiler (macOS: Xcode). The precompiled
# libraries (several GB) are the one thing that is not in this repository: they are cloned
# into blender/lib/ at the commit Blender v5.2.5 names for them.
# BLENDER_AI_BUILD_DIR: another build folder than build_ai/ next to blender/.
set -eu

root=$(cd "$(dirname "$0")/.." && pwd)
src=$root/blender
build=${BLENDER_AI_BUILD_DIR:-$root/build_ai}

# The library commits are the submodule entries of blender/blender at v5.2.5 (5f2fd03c).
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)  plat=macos_arm64 commit=01b4d320a5362732ec3df9b4cfbe7c2bab730861
                 bin=$build/bin/Blender.app/Contents/MacOS/Blender ;;
  Linux-x86_64)  plat=linux_x64   commit=754e07f9c992d03370bf944e66d9fb03177b0fc0
                 bin=$build/bin/blender ;;
  *) echo "build.sh: no precompiled libraries for $(uname -s) $(uname -m)" \
          "(there are some for macOS arm64 and Linux x86_64)" >&2
     exit 1 ;;
esac

stop=build
slim=0
while [ $# -gt 0 ]; do
  case "$1" in
    --libs) stop=libs; shift ;;
    --configure) stop=configure; shift ;;
    --slim) slim=1; shift ;;
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) break ;;
  esac
done
config=$src/build_files/cmake/config/blender_ai.cmake
[ "$slim" = 1 ] && config=$src/build_files/cmake/config/blender_ai_slim.cmake

for tool in git git-lfs cmake ninja; do
  command -v "$tool" >/dev/null 2>&1 || { echo "build.sh: $tool is missing" >&2; exit 1; }
done

lib=$src/lib/$plat
if [ "$(git -C "$lib" rev-parse HEAD 2>/dev/null || true)" != "$commit" ]; then
  echo "build.sh: precompiled libraries for $plat into blender/lib/$plat (several GB)"
  mkdir -p "$lib"
  [ -d "$lib/.git" ] || git -C "$lib" init -q
  git -C "$lib" remote get-url origin >/dev/null 2>&1 ||
    git -C "$lib" remote add origin "https://projects.blender.org/blender/lib-$plat.git"
  # projects.blender.org breaks off big HTTP/2 transfers: HTTP/1.1, and up to three tries.
  try=1
  until git -C "$lib" -c http.version=HTTP/1.1 fetch --depth 1 origin "$commit" &&
        git -C "$lib" -c http.version=HTTP/1.1 -c advice.detachedHead=false checkout -q FETCH_HEAD; do
    [ "$try" -lt 3 ] || { echo "build.sh: could not fetch the libraries" >&2; exit 1; }
    try=$((try + 1))
    echo "build.sh: fetch failed, try $try in 30 s" >&2
    sleep 30
  done
fi
[ "$stop" = libs ] && exit 0

cmake -G Ninja -DCMAKE_BUILD_TYPE=Release \
      -C "$config" -S "$src" -B "$build" "$@"
[ "$stop" = configure ] && exit 0

ninja -C "$build" install
echo
echo "build.sh: built $bin"
echo "          python3 client.py start --blender \"$bin\""
