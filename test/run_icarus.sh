#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
docker run --rm --network none -v "$PWD:/tt:ro" -w /tmp ghcr.io/librelane/librelane:3.0.17 sh -ec '
  iverilog -g2012 -DSMOKE -s tb -o smoke /tt/src/*.sv /tt/test/tb.v
  vvp smoke
  yosys -q -p "read_verilog -sv /tt/src/*.sv; hierarchy -check -top tt_um_kartar_r1_log8; proc; opt; select -assert-none t:\$mul"
  verilator --lint-only --top-module tt_um_kartar_r1_log8 /tt/src/*.sv
'

# The image has the Nix compiler wrapper but no make executable.
if [[ ${1:-} == --verilator ]]; then
  docker run --rm --network none -v "$PWD:/tt:ro" -w /tmp ghcr.io/librelane/librelane:3.0.17 sh -ec '
    verilator --cc --main --timing -Wno-TIMESCALEMOD -DSMOKE --top-module tb /tt/src/*.sv /tt/test/tb.v
    inc=$(echo /nix/store/*-verilator-*/share/verilator/include)
    cxx=$(echo /nix/store/*-gcc-wrapper-*/bin/g++)
    "$cxx" -std=c++20 -pthread -I"$inc" -I"$inc/vltstd" obj_dir/*.cpp \
      "$inc"/verilated.cpp "$inc"/verilated_threads.cpp "$inc"/verilated_timing.cpp -o smoke
    ./smoke
  '
fi
