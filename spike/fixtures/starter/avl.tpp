// Template definitions, included from avl.hpp (student-written in a real submission).
#pragma once
template <class K> AVL<K>::AVL() {}
template <class K> AVL<K>::AVL(const AVL&) {}
template <class K> AVL<K>::~AVL() {}
template <class K> void AVL<K>::insert(const K&) {}
template <class K> bool AVL<K>::remove(const K&) { return false; }
template <class K> bool AVL<K>::contains(const K&) const { return false; }
template <class K> std::size_t AVL<K>::size() const { return size_; }
template <class K> int AVL<K>::height() const { return 0; }
template <class K> bool AVL<K>::empty() const { return size_ == 0; }
template <class K> const K& AVL<K>::min() const { throw std::out_of_range("empty"); }
template <class K> const Node<K>* AVL<K>::root() const { return root_; }
template <class K> std::vector<K> AVL<K>::inorder() const { return {}; }
template <class K> AVL<K>::operator bool() const { return size_ != 0; }
template <class K> typename AVL<K>::iterator AVL<K>::begin() const { return {}; }
template <class K> typename AVL<K>::iterator AVL<K>::end() const { return {}; }
template <class K> template <class F> void AVL<K>::for_each(F) const {}
template <class K> void AVL<K>::visit(const std::function<void(const K&)>&) const {}
template <class K> int AVL<K>::max_height(std::size_t) { return 0; }
template <class K> const K& AVL<K>::iterator::operator*() const { return stack_.back()->key; }
template <class K> typename AVL<K>::iterator& AVL<K>::iterator::operator++() { return *this; }
template <class K> bool AVL<K>::iterator::operator!=(const iterator&) const { return false; }
template <class K> bool AVL<K>::iterator::operator==(const iterator&) const { return true; }
template <class K> std::ostream& operator<<(std::ostream& out, const AVL<K>&) { return out; }
