// Stage 05, шаг 05.9: быстрое дзета-преобразование и обращение Мёбиуса на булевой решётке
// (SOS DP), on-place, C++17.
//
// План этапа требует ограничиться битовыми масками N <= 13-20 (номиналы, масти, локальные
// наборы блокеров), поскольку для колоды из 52 карт (2^52) алгоритм неприменим.
// Здесь N = 13 (номиналы) и N = 4 (масти) — те самые ниши, что названы в плане.
//
// Сложность: наивная агрегация по подмножествам O(3^N), SOS DP O(N * 2^N) без
// дополнительной памяти (in-place). Программа проверяет совпадение с полным перебором и
// измеряет выигрыш по времени.
//
// Сборка: g++ -O3 -march=native -std=c++17 -Wall -Wextra sos_dp.cpp -o sos_dp
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <random>
#include <vector>

using Vec = std::vector<double>;

// дзета-преобразование по подмножествам: a[S] = sum_{T subset S} f(T)
static void zeta_inplace(Vec &a, int N) {
    const std::size_t M = std::size_t(1) << N;
    for (int i = 0; i < N; ++i) {
        const std::size_t bit = std::size_t(1) << i;
        for (std::size_t s = 0; s < M; ++s)
            if (s & bit) a[s] += a[s ^ bit];
    }
}

// обращение Мёбиса: из сумм по подмножествам восстанавливает f
static void mobius_inplace(Vec &a, int N) {
    const std::size_t M = std::size_t(1) << N;
    for (int i = 0; i < N; ++i) {
        const std::size_t bit = std::size_t(1) << i;
        for (std::size_t s = 0; s < M; ++s)
            if (s & bit) a[s] -= a[s ^ bit];
    }
}

// наивный эталон O(3^N): сумма по всем подмножествам каждой маски
static Vec zeta_bruteforce(const Vec &f, int N) {
    const std::size_t M = std::size_t(1) << N;
    Vec out(M, 0.0);
    for (std::size_t s = 0; s < M; ++s)
        for (std::size_t t = s;; t = (t - 1) & s) {
            out[s] += f[t];
            if (t == 0) break;
        }
    return out;
}

static double max_abs_diff(const Vec &a, const Vec &b) {
    double m = 0.0;
    for (std::size_t i = 0; i < a.size(); ++i) m = std::max(m, std::abs(a[i] - b[i]));
    return m;
}

// свёртка по объединению (OR-convolution): h[S] = sum_{A union B = S} f[A] g[B]
static Vec or_convolution(Vec f, Vec g, int N) {
    zeta_inplace(f, N);
    zeta_inplace(g, N);
    for (std::size_t i = 0; i < f.size(); ++i) f[i] *= g[i];
    mobius_inplace(f, N);
    return f;
}

// ---- прикладная задача: сколько парных комбинаций рук используют только номиналы из S
// card[r][s]: осталось ли в колоде r-й номинал s-й масти (1/0)
static Vec rank_subset_counts(const int card[13][4], int N) {
    const std::size_t M = std::size_t(1) << N;
    Vec single(M, 0.0);          // single[S] = число карт, чей номинал ровно S (однобитовая маска)
    for (int r = 0; r < N; ++r) {
        int cnt = 0;
        for (int s = 0; s < 4; ++s) cnt += card[r][s];
        single[std::size_t(1) << r] = cnt;
    }
    // памы: для каждой пары номиналов {r1,r2} число комбинаций
    Vec f(M, 0.0);
    for (int r1 = 0; r1 < N; ++r1)
        for (int r2 = r1 + 1; r2 < N; ++r2) {
            int c1 = 0, c2 = 0;
            for (int s = 0; s < 4; ++s) { c1 += card[r1][s]; c2 += card[r2][s]; }
            f[(std::size_t(1) << r1) | (std::size_t(1) << r2)] += double(c1) * double(c2);
        }
    for (int r = 0; r < N; ++r) {   // карманные пары одного номинала
        int c = 0;
        for (int s = 0; s < 4; ++s) c += card[r][s];
        f[std::size_t(1) << r] += double(c) * double(c - 1) / 2.0;
    }
    zeta_inplace(f, N);           // теперь f[S] = число комбинаций рук с номиналами внутри S
    return f;
}

int main() {
    std::printf("{\n");
    for (int N : {4, 13, 20}) {
        const std::size_t M = std::size_t(1) << N;
        std::mt19937_64 rng(20261225u + N);
        std::uniform_real_distribution<double> U(0.0, 1.0);
        Vec f(M);
        for (auto &x : f) x = U(rng);

        // 1) точность: SOS DP против полного перебора (полный перебор только при N <= 13)
        double err = -1.0;
        double t_bf = -1.0;
        if (N <= 13) {
            auto t0 = std::chrono::steady_clock::now();
            Vec ref = zeta_bruteforce(f, N);
            auto t1 = std::chrono::steady_clock::now();
            t_bf = std::chrono::duration<double>(t1 - t0).count();
            Vec a = f;
            zeta_inplace(a, N);
            err = max_abs_diff(a, ref);
            Vec b = a;
            mobius_inplace(b, N);            // обращение должно вернуть исходное
            err = std::max(err, max_abs_diff(b, f));
        }

        // 2) время SOS DP (медиана из 7 повторов)
        double t_sos = 1e30;
        for (int rep = 0; rep < 7; ++rep) {
            Vec a = f;
            auto t0 = std::chrono::steady_clock::now();
            zeta_inplace(a, N);
            auto t1 = std::chrono::steady_clock::now();
            t_sos = std::min(t_sos, std::chrono::duration<double>(t1 - t0).count());
        }

        // 3) свёртка по объединению: сверка с прямым определением при N <= 10
        double or_err = -1.0;
        if (N <= 13) {
            Vec g(M);
            for (auto &x : g) x = U(rng);
            Vec h = or_convolution(f, g, N);
            double m = 0.0;
            for (std::size_t s = 0; s < M; ++s) {
                double acc = 0.0;
                // A union B = S: и A, и B — подмножества S, объединение которых даёт S.
                for (std::size_t a = s;; a = (a - 1) & s) {
                    for (std::size_t b = s;; b = (b - 1) & s) {
                        if ((a | b) == s) acc += f[a] * g[b];
                        if (b == 0) break;
                    }
                    if (a == 0) break;
                }
                m = std::max(m, std::abs(acc - h[s]));
            }
            or_err = m;
        }

        std::printf("  \"N%d\": {\"N\": %d, \"states\": %zu, \"max_abs_error_vs_bruteforce\": %.3e, "
                    "\"or_convolution_error\": %.3e, \"seconds_sos\": %.9e, \"seconds_bruteforce\": %.9e, "
                    "\"speedup\": %s},\n",
                    N, N, M, err, or_err, t_sos, t_bf,
                    (t_bf > 0 ? ("\"" + std::to_string(t_bf / t_sos) + "\"").c_str() : "null"));
        std::fflush(stdout);
    }

    // прикладная проверка на колоде 52 карты: борд 2c 7d 9h Js Qc, рука героя AhKh — блокеры
    int card[13][4];
    for (int r = 0; r < 13; ++r) for (int s = 0; s < 4; ++s) card[r][s] = 1;
    auto idx = [](const char *c) {
        const char *R = "23456789TJQKA";
        int r = 0; while (R[r] != c[0]) ++r;
        const char *S = "cdhs";
        int s = 0; while (S[s] != c[1]) ++s;
        return std::make_pair(r, s);
    };
    for (const char *c : {"2c", "7d", "9h", "Js", "Qc", "Ah", "Kh"}) {
        auto p = idx(c); card[p.first][p.second] = 0;
    }
    Vec cnt = rank_subset_counts(card, 13);
    int full = (1 << 13) - 1;
    double total = cnt[full];
    // прямой перебор для сверки
    double brute = 0.0;
    for (int r1 = 0; r1 < 13; ++r1)
        for (int r2 = r1; r2 < 13; ++r2) {
            int c1 = 0, c2 = 0;
            for (int s = 0; s < 4; ++s) { c1 += card[r1][s]; c2 += card[r2][s]; }
            brute += (r1 == r2) ? double(c1) * (c1 - 1) / 2.0 : double(c1) * c2;
        }
    std::printf("  \"poker_application\": {\"dead_cards\": \"2c 7d 9h Js Qc AhKh\", "
                "\"N_ranks\": 13, \"states\": %d, \"combos_by_sos\": %.1f, \"combos_by_bruteforce\": %.1f, "
                "\"abs_error\": %.3e}\n}\n",
                1 << 13, total, brute, std::abs(total - brute));
    return 0;
}
