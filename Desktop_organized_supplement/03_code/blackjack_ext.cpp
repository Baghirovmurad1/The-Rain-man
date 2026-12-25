// Точный DP дилера для двухколодного блэкджека (2D H17) — хот-путь шага 3.
//
// Порт Python-функции _dealer_play / тела dealer_dist из blackjack2deck_dp.py
// с ПОБИТОВО идентичной арифметикой:
//   - рекурсия в том же порядке (idx 0..9, нулевые ранги пропускаются);
//   - p = c / tot как IEEE double (та же корректно округлённая операция,
//     что int.__truediv__ в Python);
//   - acc[k] += p * sub[k] в том же порядке; -ffp-contract=off запрещает
//     слияние a*b+c в FMA (FMA изменил бы последние биты).
//
// Сборка: ./build_blackjack_ext.sh  ->  blackjack_ext.so (ctypes в Python).
#include <cstdint>
#include <cstddef>
#include <unordered_map>
#include <array>

namespace {

struct Key {
    uint64_t code;   // состав шуза, <= 60 бит
    uint32_t st;     // (low << 4) | aces
    bool operator==(const Key& o) const { return code == o.code && st == o.st; }
};

struct KeyHash {
    size_t operator()(const Key& k) const noexcept {
        uint64_t h = k.code * 0x9e3779b97f4a7c15ull;
        h ^= (uint64_t)k.st * 0xbf58476d1ce4e5b9ull;
        h ^= h >> 31;
        return (size_t)h;
    }
};

constexpr int LOW[10] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10};

// Терминальные ответы (вне кэша, как ранние return в Python).
const double BUST[6] = {0.0, 0.0, 0.0, 0.0, 0.0, 1.0};
const double STAND[5][6] = {
    {1.0, 0.0, 0.0, 0.0, 0.0, 0.0},   // 17
    {0.0, 1.0, 0.0, 0.0, 0.0, 0.0},   // 18
    {0.0, 0.0, 1.0, 0.0, 0.0, 0.0},   // 19
    {0.0, 0.0, 0.0, 1.0, 0.0, 0.0},   // 20
    {0.0, 0.0, 0.0, 0.0, 1.0, 0.0},   // 21
};

std::unordered_map<Key, std::array<double, 6>, KeyHash> memo;

inline uint64_t total_cards(uint64_t code) {
    uint64_t tot = 0;
    for (int i = 0; i < 10; ++i) tot += (code >> (6 * i)) & 63;
    return tot;
}

const double* dealer_play(uint64_t code, int low, int aces) {
    // Порядок проверок — как в Python _dealer_play.
    int best = low;
    bool soft = false;
    if (aces && low + 10 <= 21) { best = low + 10; soft = true; }
    if (best > 21 || low > 21) return BUST;
    if (best >= 17 && !(soft && best == 17)) return STAND[best - 17];  // H17

    Key key{code, (uint32_t)((low << 4) | aces)};
    auto it = memo.find(key);
    if (it != memo.end()) return it->second.data();

    const uint64_t tot = total_cards(code);
    std::array<double, 6> acc{};  // {0,0,0,0,0,0}
    for (int idx = 0; idx < 10; ++idx) {
        const uint64_t c = (code >> (6 * idx)) & 63;
        if (!c) continue;
        const double p = (double)c / (double)tot;
        const double* sub = dealer_play(code - (1ull << (6 * idx)),
                                        low + LOW[idx], aces + (idx == 0));
        for (int k = 0; k < 6; ++k) acc[k] += p * sub[k];
    }
    // Указатели в unordered_map стабильны (node-based) при вставках.
    return memo.emplace(key, acc).first->second.data();
}

}  // namespace

extern "C" void dealer_dist_ext(uint64_t code, int up, double* out7) {
    // Тело Python dealer_dist (без кэша — кэш на стороне Python lru_cache).
    const uint64_t tot = total_cards(code);
    double acc[7] = {0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0};
    const int up_low = LOW[up];
    const int up_aces = (up == 0) ? 1 : 0;
    for (int idx = 0; idx < 10; ++idx) {
        const uint64_t c = (code >> (6 * idx)) & 63;
        if (!c) continue;
        const double p = (double)c / (double)tot;
        if ((up == 0 && idx == 9) || (up == 9 && idx == 0)) {
            acc[0] += p;  // блэкджек дилера
            continue;
        }
        const double* sub = dealer_play(code - (1ull << (6 * idx)),
                                        up_low + LOW[idx], up_aces + (idx == 0));
        for (int k = 0; k < 6; ++k) acc[k + 1] += p * sub[k];
    }
    for (int k = 0; k < 7; ++k) out7[k] = acc[k];
}

extern "C" void clear_ext() { memo.clear(); }

extern "C" size_t memo_size_ext() { return memo.size(); }
