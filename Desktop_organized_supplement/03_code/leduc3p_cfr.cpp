// Leduc-3p CFR solver (C++ port of leduc3p_cfr.py, identical update rules).
//
// Variants:
//   cfr      vanilla CFR, uniform averaging
//   cfrplus  regret-matching+, alternating updates, linear (t) averaging
//   dcfr     discounted CFR (Brown-Sandholm): params alpha beta gamma,
//            R+ *= t^alpha/(t^alpha+1), R- *= t^beta/(t^beta+1) each iter>1,
//            average weight t^gamma
//   lcfr     linear CFR: regret and average weights t
//   mccfr    external sampling, 3 focus traversals per iteration
//
// NashConv: exact best responses by policy iteration over each player's
// infosets (with optional reach pruning for the recording pass).
//
// Usage: leduc3p_cfr <tree_dir> <variant> <iterations> [seed]
//                     [alpha beta gamma] [checkpoint ...]
// Output lines: iter,nashconv,v0,v1,v2,elapsed_s
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <random>
#include <string>
#include <vector>
using namespace std;

static int N, I, ROOT;
static vector<int> kind_, player_, infoset_, nchild_, cstart_, children_, actions_;
static vector<double> probs_;
static vector<array<double, 3>> payoff_;
static vector<array<int, 3>> infoset_actions_;  // action codes, -1 padding
static vector<int> infoset_player_, infoset_nact_;
static vector<array<double, 3>> R_, S_;

enum Variant { CFR, CFRPLUS, DCFR, LCFR, MCCFR };
static Variant VAR;
static double ALPHA = 1.5, BETA = 0.0, GAMMA = 2.0;
static mt19937_64 RNG;
static double BR_PRUNE = 0.0;      // reach threshold in BR recording pass
static double CF_PRUNE = 0.0;      // heuristic full-traversal pruning threshold

static inline array<double, 3> regret_strategy(int ii) {
    array<double, 3> out{0.0, 0.0, 0.0};
    double s = 0;
    for (int a = 0; a < infoset_nact_[ii]; a++) {
        int ac = infoset_actions_[ii][a];
        double v = max(R_[ii][ac], 0.0);
        out[ac] = v; s += v;
    }
    if (s <= 0) {
        for (int a = 0; a < infoset_nact_[ii]; a++) out[infoset_actions_[ii][a]] = 1.0 / infoset_nact_[ii];
    } else {
        for (int a = 0; a < infoset_nact_[ii]; a++) out[infoset_actions_[ii][a]] /= s;
    }
    return out;
}

// ---- full traversal -------------------------------------------------------
// cf: chance+opponent reach per player (own reach tracked separately in own)
static array<double, 3> traverse(int node, array<double, 3> cf, array<double, 3> own,
                                 long long t, int update_player) {
    int k = kind_[node];
    if (k == 2) return payoff_[node];
    int cs = cstart_[node], nc = nchild_[node];
    if (k == 0) {
        array<double, 3> acc{0, 0, 0};
        for (int j = 0; j < nc; j++) {
            double p = probs_[cs + j];
            array<double, 3> cf2{cf[0] * p, cf[1] * p, cf[2] * p};
            auto u = traverse(children_[cs + j], cf2, own, t, update_player);
            for (int i = 0; i < 3; i++) acc[i] += p * u[i];
        }
        return acc;
    }
    int p = player_[node];
    int ii = infoset_[node];
    auto pi = regret_strategy(ii);
    array<array<double, 3>, 3> us;
    array<double, 3> v{0, 0, 0};
    for (int j = 0; j < nc; j++) {
        int a = actions_[cs + j];
        double pai = pi[a];
        array<double, 3> cf2 = cf, own2 = own;
        for (int i = 0; i < 3; i++) (i != p ? cf2[i] : own2[i]) *= pai;
        if (CF_PRUNE > 0 && pai == 0.0 && R_[ii][a] < -CF_PRUNE && update_player != p) {
            us[j] = v;  // surrogate: zero regret increment (heuristic, biased)
            continue;
        }
        us[j] = traverse(children_[cs + j], cf2, own2, t, update_player);
        if (pai > 0) for (int i = 0; i < 3; i++) v[i] += pai * us[j][i];
    }
    if (update_player == -1 || update_player == p) {
        double wreg = 1.0, wavg = 1.0;
        if (VAR == DCFR) wavg = pow((double)t, GAMMA);
        else if (VAR == LCFR) { wreg = (double)t; wavg = (double)t; }
        else if (VAR == CFRPLUS) wavg = (double)t;
        for (int j = 0; j < nc; j++) {
            int a = actions_[cs + j];
            double delta = wreg * cf[p] * (us[j][p] - v[p]);
            if (VAR == CFRPLUS) R_[ii][a] = max(R_[ii][a] + delta, 0.0);
            else R_[ii][a] += delta;
            S_[ii][a] += wavg * own[p] * pi[a];
        }
    }
    return v;
}

// ---- MCCFR external sampling ----------------------------------------------
static int sample_idx(const double* prs, int n) {
    double x = uniform_real_distribution<double>(0.0, 1.0)(RNG);
    double acc = 0;
    for (int i = 0; i < n; i++) { acc += prs[i]; if (x <= acc) return i; }
    return n - 1;
}

static array<double, 3> mccfr_traverse(int node, int focus, double cf, double own) {
    int k = kind_[node];
    if (k == 2) return payoff_[node];
    int cs = cstart_[node], nc = nchild_[node];
    if (k == 0) {
        int ci = sample_idx(&probs_[cs], nc);
        double p = probs_[cs + ci];
        return mccfr_traverse(children_[cs + ci], focus, cf * p, own);
    }
    int p = player_[node];
    int ii = infoset_[node];
    auto pi = regret_strategy(ii);
    if (p != focus) {
        double prs[3];
        for (int j = 0; j < nc; j++) prs[j] = pi[actions_[cs + j]];
        int ai = sample_idx(prs, nc);
        int a = actions_[cs + ai];
        return mccfr_traverse(children_[cs + ai], focus, cf * pi[a], own);
    }
    array<array<double, 3>, 3> us;
    array<double, 3> v{0, 0, 0};
    for (int j = 0; j < nc; j++) {
        int a = actions_[cs + j];
        us[j] = mccfr_traverse(children_[cs + j], focus, cf, own * pi[a]);
        for (int i = 0; i < 3; i++) v[i] += pi[a] * us[j][i];
    }
    for (int j = 0; j < nc; j++) {
        int a = actions_[cs + j];
        R_[ii][a] += cf * (us[j][p] - v[p]);
        S_[ii][a] += own * pi[a];
    }
    return v;
}

// ---- average profile, evaluation, best response ---------------------------
static vector<array<double, 3>> avg_profile() {
    vector<array<double, 3>> prof(I);
    for (int ii = 0; ii < I; ii++) {
        double s = 0;
        for (int a = 0; a < infoset_nact_[ii]; a++) s += S_[ii][infoset_actions_[ii][a]];
        prof[ii] = {0, 0, 0};
        if (s <= 0) {
            for (int a = 0; a < infoset_nact_[ii]; a++) prof[ii][infoset_actions_[ii][a]] = 1.0 / infoset_nact_[ii];
        } else {
            for (int a = 0; a < infoset_nact_[ii]; a++) { int ac = infoset_actions_[ii][a]; prof[ii][ac] = S_[ii][ac] / s; }
        }
    }
    return prof;
}

static array<double, 3> eval_rec(int node, const vector<array<double, 3>>& prof) {
    int k = kind_[node];
    if (k == 2) return payoff_[node];
    int cs = cstart_[node], nc = nchild_[node];
    array<double, 3> acc{0, 0, 0};
    if (k == 0) {
        for (int j = 0; j < nc; j++) {
            double p = probs_[cs + j];
            auto u = eval_rec(children_[cs + j], prof);
            for (int i = 0; i < 3; i++) acc[i] += p * u[i];
        }
        return acc;
    }
    int ii = infoset_[node];
    for (int j = 0; j < nc; j++) {
        double pi = prof[ii][actions_[cs + j]];
        if (pi > 0) {
            auto u = eval_rec(children_[cs + j], prof);
            for (int i = 0; i < 3; i++) acc[i] += pi * u[i];
        }
    }
    return acc;
}

// BR for player p: policy iteration. record[ii][a] += reach * u_p(child a).
static vector<array<double, 3>> g_record;
static vector<int> g_policy;      // chosen action code per infoset of player p
static int g_br_player;

static array<double, 3> br_rec(int node, double reach, bool record) {
    int k = kind_[node];
    if (k == 2) return payoff_[node];
    int cs = cstart_[node], nc = nchild_[node];
    if (record && BR_PRUNE > 0 && reach < BR_PRUNE) return payoff_[node]; // pruned estimate
    if (k == 0) {
        array<double, 3> acc{0, 0, 0};
        for (int j = 0; j < nc; j++) {
            double p = probs_[cs + j];
            auto u = br_rec(children_[cs + j], reach * p, record);
            for (int i = 0; i < 3; i++) acc[i] += p * u[i];
        }
        return acc;
    }
    int p = player_[node];
    int ii = infoset_[node];
    if (p == g_br_player) {
        array<double, 3> chosen{0, 0, 0};
        for (int j = 0; j < nc; j++) {
            int a = actions_[cs + j];
            auto u = br_rec(children_[cs + j], reach, record);
            if (record) g_record[ii][a] += reach * u[p];
            if (a == g_policy[ii]) chosen = u;
        }
        return chosen;
    }
    extern vector<array<double, 3>> g_prof;
    array<double, 3> acc{0, 0, 0};
    for (int j = 0; j < nc; j++) {
        double pi = g_prof[ii][actions_[cs + j]];
        if (pi > 0) {
            auto u = br_rec(children_[cs + j], reach * pi, record);
            for (int i = 0; i < 3; i++) acc[i] += pi * u[i];
        }
    }
    return acc;
}
vector<array<double, 3>> g_prof;

static double br_value(int p, const vector<array<double, 3>>& prof) {
    g_prof = prof;
    g_br_player = p;
    g_policy.assign(I, -1);
    for (int ii = 0; ii < I; ii++)
        if (infoset_player_[ii] == p) g_policy[ii] = infoset_actions_[ii][0];
    for (int iter = 0; iter < 500; iter++) {
        g_record.assign(I, {0, 0, 0});
        br_rec(ROOT, 1.0, true);
        bool changed = false;
        for (int ii = 0; ii < I; ii++) {
            if (infoset_player_[ii] != p) continue;
            int best = infoset_actions_[ii][0];
            for (int a = 0; a < infoset_nact_[ii]; a++) {
                int ac = infoset_actions_[ii][a];
                if (g_record[ii][ac] > g_record[ii][best]) best = ac;
            }
            if (best != g_policy[ii]) { g_policy[ii] = best; changed = true; }
        }
        if (!changed) break;
    }
    return br_rec(ROOT, 1.0, false)[p];
}

static double nashconv(const vector<array<double, 3>>& prof, array<double, 3>& val) {
    val = eval_rec(ROOT, prof);
    double tot = 0;
    for (int p = 0; p < 3; p++) tot += br_value(p, prof) - val[p];
    return tot;
}

// ---- IO -------------------------------------------------------------------
template <typename T>
static vector<T> read_col(const string& dir, const char* name, int n) {
    ifstream in(dir + "/" + name);
    vector<T> v; v.reserve(n);
    T x; while (in >> x) v.push_back(x);
    return v;
}

int main(int argc, char** argv) {
    if (argc < 4) { cerr << "usage: leduc3p_cfr <tree_dir> <variant> <iterations> [seed] [alpha beta gamma] [checkpoints...]\n"; return 1; }
    string dir = argv[1];
    string var = argv[2];
    long long iters = atoll(argv[3]);
    unsigned long long seed = argc > 4 ? strtoull(argv[4], nullptr, 10) : 20261224ULL;
    int argi = 5;
    if (VAR == DCFR || var == "dcfr") {
        if (argc > 7) { ALPHA = atof(argv[5]); BETA = atof(argv[6]); GAMMA = atof(argv[7]); argi = 8; }
    }
    vector<long long> checks;
    for (int i = argi; i < argc; i++) {
        if (string(argv[i]).rfind("brprune=", 0) == 0) { BR_PRUNE = atof(string(argv[i]).substr(8).c_str()); continue; }
        if (string(argv[i]).rfind("cfprune=", 0) == 0) { CF_PRUNE = atof(string(argv[i]).substr(8).c_str()); continue; }
        checks.push_back(atoll(argv[i]));
    }
    if (var == "cfr") VAR = CFR;
    else if (var == "cfrplus") VAR = CFRPLUS;
    else if (var == "dcfr") VAR = DCFR;
    else if (var == "lcfr") VAR = LCFR;
    else if (var == "mccfr") VAR = MCCFR;
    else { cerr << "unknown variant\n"; return 1; }
    RNG.seed(seed);

    ifstream meta(dir + "/meta.txt");
    meta >> N >> I >> ROOT;
    kind_ = read_col<int>(dir, "kind.txt", N);
    player_ = read_col<int>(dir, "player.txt", N);
    infoset_ = read_col<int>(dir, "infoset.txt", N);
    nchild_ = read_col<int>(dir, "nchild.txt", N);
    cstart_ = read_col<int>(dir, "cstart.txt", N);
    children_ = read_col<int>(dir, "children.txt", N);
    actions_ = read_col<int>(dir, "actions.txt", N);
    probs_ = read_col<double>(dir, "probs.txt", N);
    {
        ifstream in(dir + "/payoff.txt");
        payoff_.resize(N);
        for (int i = 0; i < N; i++) in >> payoff_[i][0] >> payoff_[i][1] >> payoff_[i][2];
    }
    infoset_actions_.assign(I, {-1, -1, -1});
    infoset_player_.assign(I, -1);
    infoset_nact_.assign(I, 0);
    for (int node = 0; node < N; node++) {
        if (kind_[node] != 1) continue;
        int ii = infoset_[node], p = player_[node];
        infoset_player_[ii] = p;
        int cs = cstart_[node];
        if (infoset_nact_[ii] == 0) {
            for (int j = 0; j < nchild_[node]; j++) infoset_actions_[ii][j] = actions_[cs + j];
            infoset_nact_[ii] = nchild_[node];
        }
    }
    R_.assign(I, {0, 0, 0});
    S_.assign(I, {0, 0, 0});

    auto t0 = chrono::steady_clock::now();
    auto elapsed = [&]() { return chrono::duration<double>(chrono::steady_clock::now() - t0).count(); };
    size_t cidx = 0;
    for (long long t = 1; t <= iters; t++) {
        if (VAR == MCCFR) {
            for (int f = 0; f < 3; f++) mccfr_traverse(ROOT, f, 1.0, 1.0);
        } else {
            if (VAR == DCFR && t > 1) {
                double fp = pow((double)t, ALPHA) / (pow((double)t, ALPHA) + 1.0);
                double fn = pow((double)t, BETA) / (pow((double)t, BETA) + 1.0);
                for (int ii = 0; ii < I; ii++)
                    for (int a = 0; a < 3; a++)
                        R_[ii][a] *= (R_[ii][a] > 0 ? fp : fn);
            }
            if (VAR == CFRPLUS)
                for (int p = 0; p < 3; p++) traverse(ROOT, {1, 1, 1}, {1, 1, 1}, t, p);
            else
                traverse(ROOT, {1, 1, 1}, {1, 1, 1}, t, -1);
        }
        while (cidx < checks.size() && checks[cidx] == t) {
            auto prof = avg_profile();
            array<double, 3> val;
            double nc = nashconv(prof, val);
            printf("%lld,%.10g,%.10g,%.10g,%.10g,%.4f\n", t, nc, val[0], val[1], val[2], elapsed());
            fflush(stdout);
            cidx++;
        }
    }
    if (cidx < checks.size()) {  // final = last iteration if not requested
        auto prof = avg_profile();
        array<double, 3> val;
        double nc = nashconv(prof, val);
        printf("%lld,%.10g,%.10g,%.10g,%.10g,%.4f\n", iters, nc, val[0], val[1], val[2], elapsed());
    }
    return 0;
}
