// Every standard header libstdc++ ships for the language mode (bits/stdc++.h picks them by
// __cplusplus), plus a few uses that instantiate templates.
#include <bits/stdc++.h>
int main() {
    std::map<std::string, std::vector<int>> m{{"a", {1, 2}}};
    std::ostringstream out;
    for (auto& [k, v] : m) out << k << v.size();
#if __cplusplus >= 202002L
    auto evens = std::views::iota(0, 10) | std::views::filter([](int x) { return x % 2 == 0; });
    for (int x : evens) out << x;
    std::span<const int> s(m["a"]);
    out << s.size() << (std::popcount(7u) == 3);
#endif
    return out.str().empty();
}
