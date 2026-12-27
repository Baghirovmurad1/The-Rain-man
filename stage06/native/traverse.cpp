// Original Stage 06 C++17 traversal. Arrays use parent-before-child ordering.
#include <algorithm>
#include <vector>
extern "C" int rainman_traverse(int n, int players, int infos, int slots_count,
    int target, const int* owner, const int* info, const int* offsets,
    const int* child, const int* slot, const double* chance,
    const double* payoff, const int* info_owner, const int* info_offsets,
    const double* policy, double* delta, double* own_at_info, double* root_value) {
    try {
        std::vector<double> value(n), cf(n, 0.0), own(n, 0.0);
        std::fill(delta, delta + slots_count, 0.0);
        std::fill(own_at_info, own_at_info + infos, -1.0);
        for (int i = n - 1; i >= 0; --i) {
            if (owner[i] == -2) {
                value[i] = payoff[i * players + target];
            } else {
                double v = 0.0;
                for (int e = offsets[i]; e < offsets[i+1]; ++e) {
                    double p = owner[i] == -1 ? chance[e] : policy[slot[e]];
                    v += p * value[child[e]];
                }
                value[i] = v;
            }
        }
        *root_value = value[0];
        cf[0] = own[0] = 1.0;
        for (int i = 0; i < n; ++i) {
            if (owner[i] == -2) continue;
            int id = info[i];
            if (owner[i] == target && own_at_info[id] < 0.0) own_at_info[id] = own[i];
            for (int e = offsets[i]; e < offsets[i+1]; ++e) {
                int c = child[e];
                double p = owner[i] == -1 ? chance[e] : policy[slot[e]];
                bool mine = owner[i] == target;
                cf[c] = cf[i] * (mine ? 1.0 : p);
                own[c] = own[i] * (mine ? p : 1.0);
                if (mine) delta[slot[e]] += cf[i] * (value[c] - value[i]);
            }
        }
        return 0;
    } catch (...) { return -1; }
}
