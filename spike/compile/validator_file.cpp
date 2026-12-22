// A validator copy of one test file: six cases, picked by argv[1]: the full test with its checks, against the stand-ins.
#include <map>
#include <sstream>
#include <string>
#include <vector>
#include "standins.hpp"

namespace check {
std::map<int, std::string> failures;
template <class A, class B> void eq(int line, const char* text, const A& a, const B& b) {
    if (a == b) return;
    std::ostringstream m;
    m << text << ": was " << a << ", expected " << b;
    failures[line] = m.str();
}
inline std::ostream& operator<<(std::ostream& o, const std::vector<int>& v) { return o << describe_0(v); }
void eq(int line, const char* text, const std::vector<int>& a, const std::vector<int>& b) {
    if (a != b) failures[line] = std::string(text) + ": was " + describe_0(a) + ", expected " + describe_0(b);
}
}  // namespace check

static int case_0() {
    AVL<int> t;
    std::vector<int> keys;
    for (int i = 1; i <= 20; i++) keys.push_back((i * 7) % 20 + 1);
    for (int k : keys) t.insert(k);
    int prev = -1;
    bool sorted = true;
    int seen = 0;
    for (auto it = t.begin(); it != t.end(); ++it) {
        int k = *it;
        sorted = sorted && prev < k;
        prev = k;
        seen += k;
    }
    check::eq(35, "sorted", sorted, true);
    check::eq(38, "seen", seen, 210);
    std::ostringstream out;
    out << t;
    check::eq(41, "out.str()", out.str(), std::string("[1 2 3]"));
    auto n = t.size();
    int visited = 0;
    t.for_each([&](const int& k) { visited += k; });
    check::eq(49, "visited", visited, 210);
    check::eq(52, "n", n, std::size_t(20));
    std::string shape = t.height() > 4 ? "tall" : "short";
    check::eq(45, "shape", shape, std::string("short"));
    bool caught = false;
    try {
        AVL<int> empty;
        (void)empty.min();
    } catch (const std::out_of_range&) {
        caught = true;
    }
    check::eq(64, "caught", caught, true);
    check::eq(73, "keys", t.inorder(), std::vector<int>{3, 5, 8});
    check::eq(55, "t.contains(5)", t.contains(5), true);
    std::map<std::string, int> tally;
    for (auto& [line, msg] : check::failures) tally[msg.substr(0, msg.find(':'))]++;
    return int(tally.size());
}
static int case_1() {
    AVL<int> t;
    std::vector<int> keys;
    for (int i = 1; i <= 20; i++) keys.push_back((i * 7) % 20 + 1);
    for (int k : keys) t.insert(k);
    int prev = -1;
    bool sorted = true;
    int seen = 0;
    for (auto it = t.begin(); it != t.end(); ++it) {
        int k = *it;
        sorted = sorted && prev < k;
        prev = k;
        seen += k;
    }
    check::eq(35, "sorted", sorted, true);
    check::eq(38, "seen", seen, 210);
    std::ostringstream out;
    out << t;
    check::eq(41, "out.str()", out.str(), std::string("[1 2 3]"));
    auto n = t.size();
    int visited = 0;
    t.for_each([&](const int& k) { visited += k; });
    check::eq(49, "visited", visited, 210);
    check::eq(52, "n", n, std::size_t(20));
    std::string shape = t.height() > 4 ? "tall" : "short";
    check::eq(45, "shape", shape, std::string("short"));
    bool caught = false;
    try {
        AVL<int> empty;
        (void)empty.min();
    } catch (const std::out_of_range&) {
        caught = true;
    }
    check::eq(64, "caught", caught, true);
    check::eq(73, "keys", t.inorder(), std::vector<int>{3, 5, 8});
    check::eq(55, "t.contains(5)", t.contains(5), true);
    std::map<std::string, int> tally;
    for (auto& [line, msg] : check::failures) tally[msg.substr(0, msg.find(':'))]++;
    return int(tally.size());
}
static int case_2() {
    AVL<int> t;
    std::vector<int> keys;
    for (int i = 1; i <= 20; i++) keys.push_back((i * 7) % 20 + 1);
    for (int k : keys) t.insert(k);
    int prev = -1;
    bool sorted = true;
    int seen = 0;
    for (auto it = t.begin(); it != t.end(); ++it) {
        int k = *it;
        sorted = sorted && prev < k;
        prev = k;
        seen += k;
    }
    check::eq(35, "sorted", sorted, true);
    check::eq(38, "seen", seen, 210);
    std::ostringstream out;
    out << t;
    check::eq(41, "out.str()", out.str(), std::string("[1 2 3]"));
    auto n = t.size();
    int visited = 0;
    t.for_each([&](const int& k) { visited += k; });
    check::eq(49, "visited", visited, 210);
    check::eq(52, "n", n, std::size_t(20));
    std::string shape = t.height() > 4 ? "tall" : "short";
    check::eq(45, "shape", shape, std::string("short"));
    bool caught = false;
    try {
        AVL<int> empty;
        (void)empty.min();
    } catch (const std::out_of_range&) {
        caught = true;
    }
    check::eq(64, "caught", caught, true);
    check::eq(73, "keys", t.inorder(), std::vector<int>{3, 5, 8});
    check::eq(55, "t.contains(5)", t.contains(5), true);
    std::map<std::string, int> tally;
    for (auto& [line, msg] : check::failures) tally[msg.substr(0, msg.find(':'))]++;
    return int(tally.size());
}
static int case_3() {
    AVL<int> t;
    std::vector<int> keys;
    for (int i = 1; i <= 20; i++) keys.push_back((i * 7) % 20 + 1);
    for (int k : keys) t.insert(k);
    int prev = -1;
    bool sorted = true;
    int seen = 0;
    for (auto it = t.begin(); it != t.end(); ++it) {
        int k = *it;
        sorted = sorted && prev < k;
        prev = k;
        seen += k;
    }
    check::eq(35, "sorted", sorted, true);
    check::eq(38, "seen", seen, 210);
    std::ostringstream out;
    out << t;
    check::eq(41, "out.str()", out.str(), std::string("[1 2 3]"));
    auto n = t.size();
    int visited = 0;
    t.for_each([&](const int& k) { visited += k; });
    check::eq(49, "visited", visited, 210);
    check::eq(52, "n", n, std::size_t(20));
    std::string shape = t.height() > 4 ? "tall" : "short";
    check::eq(45, "shape", shape, std::string("short"));
    bool caught = false;
    try {
        AVL<int> empty;
        (void)empty.min();
    } catch (const std::out_of_range&) {
        caught = true;
    }
    check::eq(64, "caught", caught, true);
    check::eq(73, "keys", t.inorder(), std::vector<int>{3, 5, 8});
    check::eq(55, "t.contains(5)", t.contains(5), true);
    std::map<std::string, int> tally;
    for (auto& [line, msg] : check::failures) tally[msg.substr(0, msg.find(':'))]++;
    return int(tally.size());
}
static int case_4() {
    AVL<int> t;
    std::vector<int> keys;
    for (int i = 1; i <= 20; i++) keys.push_back((i * 7) % 20 + 1);
    for (int k : keys) t.insert(k);
    int prev = -1;
    bool sorted = true;
    int seen = 0;
    for (auto it = t.begin(); it != t.end(); ++it) {
        int k = *it;
        sorted = sorted && prev < k;
        prev = k;
        seen += k;
    }
    check::eq(35, "sorted", sorted, true);
    check::eq(38, "seen", seen, 210);
    std::ostringstream out;
    out << t;
    check::eq(41, "out.str()", out.str(), std::string("[1 2 3]"));
    auto n = t.size();
    int visited = 0;
    t.for_each([&](const int& k) { visited += k; });
    check::eq(49, "visited", visited, 210);
    check::eq(52, "n", n, std::size_t(20));
    std::string shape = t.height() > 4 ? "tall" : "short";
    check::eq(45, "shape", shape, std::string("short"));
    bool caught = false;
    try {
        AVL<int> empty;
        (void)empty.min();
    } catch (const std::out_of_range&) {
        caught = true;
    }
    check::eq(64, "caught", caught, true);
    check::eq(73, "keys", t.inorder(), std::vector<int>{3, 5, 8});
    check::eq(55, "t.contains(5)", t.contains(5), true);
    std::map<std::string, int> tally;
    for (auto& [line, msg] : check::failures) tally[msg.substr(0, msg.find(':'))]++;
    return int(tally.size());
}
static int case_5() {
    AVL<int> t;
    std::vector<int> keys;
    for (int i = 1; i <= 20; i++) keys.push_back((i * 7) % 20 + 1);
    for (int k : keys) t.insert(k);
    int prev = -1;
    bool sorted = true;
    int seen = 0;
    for (auto it = t.begin(); it != t.end(); ++it) {
        int k = *it;
        sorted = sorted && prev < k;
        prev = k;
        seen += k;
    }
    check::eq(35, "sorted", sorted, true);
    check::eq(38, "seen", seen, 210);
    std::ostringstream out;
    out << t;
    check::eq(41, "out.str()", out.str(), std::string("[1 2 3]"));
    auto n = t.size();
    int visited = 0;
    t.for_each([&](const int& k) { visited += k; });
    check::eq(49, "visited", visited, 210);
    check::eq(52, "n", n, std::size_t(20));
    std::string shape = t.height() > 4 ? "tall" : "short";
    check::eq(45, "shape", shape, std::string("short"));
    bool caught = false;
    try {
        AVL<int> empty;
        (void)empty.min();
    } catch (const std::out_of_range&) {
        caught = true;
    }
    check::eq(64, "caught", caught, true);
    check::eq(73, "keys", t.inorder(), std::vector<int>{3, 5, 8});
    check::eq(55, "t.contains(5)", t.contains(5), true);
    std::map<std::string, int> tally;
    for (auto& [line, msg] : check::failures) tally[msg.substr(0, msg.find(':'))]++;
    return int(tally.size());
}
int main(int argc, char** argv) {
    switch (argc > 1 ? argv[1][0] - '0' : 0) {
    case 0: return case_0();
    case 1: return case_1();
    case 2: return case_2();
    case 3: return case_3();
    case 4: return case_4();
    case 5: return case_5();
    }
    return 2;
}
