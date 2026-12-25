#!/bin/sh
# Сборка C++ хот-пути дилера (blackjack_ext.so) для blackjack2deck_dp.py.
# Флаги: -O2 без -ffast-math; -ffp-contract=off — запрет FMA-слияний,
# чтобы результаты были побитово идентичны эталонной Python-реализации.
set -e
cd "$(dirname "$0")"
g++ -O2 -std=c++17 -fPIC -shared -ffp-contract=off -o blackjack_ext.so blackjack_ext.cpp
echo "built $(pwd)/blackjack_ext.so"
