// C++20 without std::ranges: concepts, span, <bit>, three-way comparison, designated init.
#include <bits/stdc++.h>
template <class T> concept Sortable = requires(T a, T b) { { a < b } -> std::convertible_to<bool>; };
struct P { int x, y; auto operator<=>(const P&) const = default; };
template <Sortable T> bool lt(T a, T b) { return a < b; }
int main() {
    std::vector<int> v{3, 1, 2};
    std::span<const int> s(v);
    P a{.x = 1, .y = 2}, b{.x = 1, .y = 3};
    return lt(1, 2) && (a < b) && s.size() == 3 && std::popcount(7u) == 3 ? 0 : 1;
}
