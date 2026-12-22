// One std::ranges use per line, to see which fail under libclang 15.
#include <algorithm>
#include <ranges>
#include <vector>
int main() {
    std::vector<int> v{3, 1, 2};
    std::ranges::sort(v);                                         // algorithm on a container
    auto it = std::ranges::find(v, 2);                            // algorithm returning an iterator
    for (int x : v | std::views::reverse) (void)x;               // view adaptor over a container
    for (int x : std::views::iota(0, 3)) (void)x;                 // iota alone
    for (int x : v | std::views::filter([](int x) { return x > 1; })) (void)x;  // filter with a lambda
    return it == v.end();
}
