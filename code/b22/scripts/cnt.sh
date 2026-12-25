#!/usr/bin/env bash
set -eu
E=${B22_ENGINE:-"$(dirname "$0")/../b22_engine"}
D=${1:-.}
mkdir -p "$D"
"$E" mode=count decks=6 das=1 cut=78 shoes=10000000 seed=31 batches=40 > "$D/cnt_6d_s17_das_78.json"
"$E" mode=count decks=6 h17=1 das=1 cut=78 shoes=10000000 seed=32 batches=40 > "$D/cnt_6d_h17_das_78.json"
"$E" mode=count decks=6 das=1 cut=52 shoes=8000000 seed=33 batches=40 > "$D/cnt_6d_s17_das_52.json"
"$E" mode=count decks=8 h17=1 das=1 cut=104 shoes=6000000 seed=34 batches=40 > "$D/cnt_8d_h17_das_104.json"
"$E" mode=count decks=2 h17=1 das=1 cut=26 shoes=30000000 seed=35 batches=40 > "$D/cnt_2d_h17_das_26.json"
echo done
