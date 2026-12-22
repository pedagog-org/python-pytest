// A runner copy of one case ("Iterators, printing and callbacks"): the test's flow and
// its calls into the student's code; values sent, no expected values.
#include <sstream>
#include <vector>
#include "avl.hpp"
#include "link.hpp"

namespace L = pedagog::link;

int main() {
    AVL<int> t;
    std::vector<int> keys;
    for (int i = 1; i <= 20; i++) keys.push_back((i * 7) % 20 + 1);
    for (int k : keys) { t.insert(k); L::send_void(); }
    int prev = -1;
    bool sorted = true;
    for (auto it = t.begin(); (L::decision(31, it != t.end()), it != t.end()); ++it) {
        int k = *it;
        L::send(L::RETURNED, k);
        sorted = sorted && prev < k;
        prev = k;
    }
    std::ostringstream out;
    out << t;
    L::send(L::RETURNED, out.str());
    L::send(L::RETURNED, static_cast<uint64_t>(t.size()));
    int visited = 0;
    t.for_each([&](const int& k) { visited += k; L::send(L::CALLED, k); });
    L::send(L::RETURNED, t.height());
    bool caught = false;
    try {
        AVL<int> empty;
        (void)empty.min();
    } catch (const std::out_of_range& e) {
        caught = true;
        L::send(L::THREW, std::string(e.what()));
    }
    L::decision(61, caught);
    L::send(L::RETURNED, t.inorder());
    L::send(L::RETURNED, t.contains(5));
    L::port().frame(L::DONE, nullptr, 0);
    L::port().flush();
    return 0;
}
