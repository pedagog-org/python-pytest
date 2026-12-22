// The starter's interface: what students implement. The tests call into it.
#pragma once
#include <cstddef>
#include <functional>
#include <ostream>
#include <stdexcept>
#include <string>
#include <vector>

extern int avl_rotations;  // an extern global the tests may read

template <class K>
struct Node {
    K key;
    int height;
    Node* left;
    Node* right;
};

template <class K>
class AVL {
public:
    class iterator {
    public:
        const K& operator*() const;
        iterator& operator++();
        bool operator!=(const iterator& other) const;
        bool operator==(const iterator& other) const;
    private:
        friend class AVL;
        std::vector<const Node<K>*> stack_;
    };

    AVL();
    AVL(const AVL& other);
    ~AVL();

    void insert(const K& key);
    bool remove(const K& key);
    bool contains(const K& key) const;
    std::size_t size() const;
    int height() const;
    bool empty() const;
    const K& min() const;  // throws std::out_of_range when empty
    const Node<K>* root() const;
    std::vector<K> inorder() const;
    explicit operator bool() const;

    iterator begin() const;
    iterator end() const;

    template <class F>
    void for_each(F visit) const;                          // template callback
    void visit(const std::function<void(const K&)>& f) const;  // type-erased callback

    static int max_height(std::size_t n);

private:
    Node<K>* root_ = nullptr;
    std::size_t size_ = 0;
};

template <class K>
std::ostream& operator<<(std::ostream& out, const AVL<K>& t);

class Interpreter {
public:
    std::string run(const std::string& line);
    int commands() const { return commands_; }
private:
    AVL<int> tree_;
    int commands_ = 0;
};

#include "avl.tpp"
