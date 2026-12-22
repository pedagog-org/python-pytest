// The author's own helpers (tests/unit/checks.hpp): they walk the student's nodes.
#pragma once
#include <cstdlib>
#include "avl.hpp"

template <class K>
int checked_height(const Node<K>* n, bool& ok) {
    if (n == nullptr) return 0;                                    // @c helper-null-compare: BinaryOperator
    int l = checked_height(n->left, ok), r = checked_height(n->right, ok);  // @c helper-field-read: MemberRefExpr
    if (std::abs(l - r) > 1 || n->height != 1 + (l > r ? l : r)) ok = false;  // @c helper-or: BinaryOperator
    return 1 + (l > r ? l : r);
}

template <class K>
bool is_avl(const Node<K>* root) {
    bool ok = true;
    checked_height(root, ok);
    return ok;
}

// Not a template: every name in it resolves to its declaration.
inline int leftmost_key(const Node<int>* n) {
    while (n->left != nullptr) n = n->left;                          // @c helper-nontemplate-field: MemberRefExpr
    return n->key;
}
