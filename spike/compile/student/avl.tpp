// A real AVL implementation, standing in for a student's (templates compile in every TU
// that uses them, so this is part of each runner case's compile).
#pragma once
#include <algorithm>
#include <sstream>

template <class K> static int h(const Node<K>* n) { return n ? n->height : 0; }
template <class K> static void fix(Node<K>* n) { n->height = 1 + std::max(h(n->left), h(n->right)); }
template <class K> static Node<K>* rot_right(Node<K>* y) {
    Node<K>* x = y->left; y->left = x->right; x->right = y; fix(y); fix(x); ++avl_rotations; return x;
}
template <class K> static Node<K>* rot_left(Node<K>* x) {
    Node<K>* y = x->right; x->right = y->left; y->left = x; fix(x); fix(y); ++avl_rotations; return y;
}
template <class K> static Node<K>* balance(Node<K>* n) {
    fix(n);
    int b = h(n->left) - h(n->right);
    if (b > 1) { if (h(n->left->left) < h(n->left->right)) n->left = rot_left(n->left); return rot_right(n); }
    if (b < -1) { if (h(n->right->right) < h(n->right->left)) n->right = rot_right(n->right); return rot_left(n); }
    return n;
}
template <class K> static Node<K>* ins(Node<K>* n, const K& k, bool& added) {
    if (!n) { added = true; return new Node<K>{k, 1, nullptr, nullptr}; }
    if (k < n->key) n->left = ins(n->left, k, added);
    else if (n->key < k) n->right = ins(n->right, k, added);
    else return n;
    return balance(n);
}
template <class K> static Node<K>* pop_min(Node<K>* n, Node<K>*& out) {
    if (!n->left) { out = n; return n->right; }
    n->left = pop_min(n->left, out);
    return balance(n);
}
template <class K> static Node<K>* del(Node<K>* n, const K& k, bool& removed) {
    if (!n) return nullptr;
    if (k < n->key) n->left = del(n->left, k, removed);
    else if (n->key < k) n->right = del(n->right, k, removed);
    else {
        removed = true;
        Node<K>* l = n->left; Node<K>* r = n->right; delete n;
        if (!r) return l;
        Node<K>* m; r = pop_min(r, m); m->left = l; m->right = r; return balance(m);
    }
    return balance(n);
}
template <class K> static void free_all(Node<K>* n) { if (n) { free_all(n->left); free_all(n->right); delete n; } }
template <class K> static Node<K>* copy_all(const Node<K>* n) {
    return n ? new Node<K>{n->key, n->height, copy_all(n->left), copy_all(n->right)} : nullptr;
}
template <class K> static void walk(const Node<K>* n, std::vector<K>& out) {
    if (n) { walk(n->left, out); out.push_back(n->key); walk(n->right, out); }
}

template <class K> AVL<K>::AVL() {}
template <class K> AVL<K>::AVL(const AVL& o) : root_(copy_all(o.root_)), size_(o.size_) {}
template <class K> AVL<K>::~AVL() { free_all(root_); }
template <class K> void AVL<K>::insert(const K& k) { bool a = false; root_ = ins(root_, k, a); size_ += a; }
template <class K> bool AVL<K>::remove(const K& k) { bool r = false; root_ = del(root_, k, r); size_ -= r; return r; }
template <class K> bool AVL<K>::contains(const K& k) const {
    for (const Node<K>* n = root_; n;) { if (k < n->key) n = n->left; else if (n->key < k) n = n->right; else return true; }
    return false;
}
template <class K> std::size_t AVL<K>::size() const { return size_; }
template <class K> int AVL<K>::height() const { return h(root_); }
template <class K> bool AVL<K>::empty() const { return size_ == 0; }
template <class K> const K& AVL<K>::min() const {
    if (!root_) throw std::out_of_range("empty tree");
    const Node<K>* n = root_; while (n->left) n = n->left; return n->key;
}
template <class K> const Node<K>* AVL<K>::root() const { return root_; }
template <class K> std::vector<K> AVL<K>::inorder() const { std::vector<K> v; walk(root_, v); return v; }
template <class K> AVL<K>::operator bool() const { return size_ != 0; }
template <class K> typename AVL<K>::iterator AVL<K>::begin() const {
    iterator it; for (const Node<K>* n = root_; n; n = n->left) it.stack_.push_back(n); return it;
}
template <class K> typename AVL<K>::iterator AVL<K>::end() const { return {}; }
template <class K> template <class F> void AVL<K>::for_each(F visit) const { for (const K& k : inorder()) visit(k); }
template <class K> void AVL<K>::visit(const std::function<void(const K&)>& f) const { for_each(f); }
template <class K> int AVL<K>::max_height(std::size_t n) { int hh = 0; while ((std::size_t(1) << hh) <= n) ++hh; return hh * 3 / 2 + 1; }
template <class K> const K& AVL<K>::iterator::operator*() const { return stack_.back()->key; }
template <class K> typename AVL<K>::iterator& AVL<K>::iterator::operator++() {
    const Node<K>* n = stack_.back(); stack_.pop_back();
    for (n = n->right; n; n = n->left) stack_.push_back(n);
    return *this;
}
template <class K> bool AVL<K>::iterator::operator!=(const iterator& o) const { return stack_ != o.stack_; }
template <class K> bool AVL<K>::iterator::operator==(const iterator& o) const { return stack_ == o.stack_; }
template <class K> std::ostream& operator<<(std::ostream& out, const AVL<K>& t) {
    out << '['; bool first = true;
    for (const K& k : t) { out << (first ? "" : " ") << k; first = false; }
    return out << ']';
}
