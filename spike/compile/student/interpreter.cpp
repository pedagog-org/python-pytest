// The student's non-template code: compiled once per submission, linked into every case.
#include "avl.hpp"
#include <sstream>

int avl_rotations = 0;

std::string Interpreter::run(const std::string& line) {
    std::istringstream in(line);
    std::string cmd;
    int k = 0;
    in >> cmd >> k;
    ++commands_;
    if (cmd == "insert") { tree_.insert(k); return "ok"; }
    if (cmd == "delete") return tree_.remove(k) ? "ok" : "missing";
    if (cmd == "find") return tree_.contains(k) ? "found" : "missing";
    if (cmd == "height") return std::to_string(tree_.height());
    if (cmd == "inorder") { std::ostringstream out; out << tree_; return out.str(); }
    return "unknown command";
}
