// Generated stand-ins (shape only): the interface's names and signatures, bodies read the link.
#pragma once
#include <cstddef>
#include <functional>
#include <map>
#include <ostream>
#include <stdexcept>
#include <string>
#include <vector>
#include "link.hpp"
namespace standin { using namespace pedagog::link;
struct ObjectId { uint64_t id = 0; bool operator==(const ObjectId& o) const { return id == o.id; } };
inline std::map<uint64_t, std::map<std::string, std::string>>& fields() { static std::map<uint64_t, std::map<std::string, std::string>> f; return f; }
[[noreturn]] inline void rethrow(const std::string& type, const std::string& what) {
    if (type == "std::out_of_range") throw std::out_of_range(what);
    if (type == "std::invalid_argument") throw std::invalid_argument(what);
    if (type == "std::length_error") throw std::length_error(what);
    if (type == "std::logic_error") throw std::logic_error(what);
    if (type == "std::runtime_error") throw std::runtime_error(what);
    throw std::runtime_error(type + ": " + what);
}
template <class T> T value_or_throw() {
    std::string p; uint8_t t = port().next(p);
    if (t == THREW) { auto bar = p.find('|'); rethrow(p.substr(0, bar), p.substr(bar + 1)); }
    if (t != RETURNED) std::abort();
    if constexpr (std::is_arithmetic_v<T>) { T v; std::memcpy(&v, p.data(), sizeof v); return v; }
    else { T v; v.resize(p.size() / sizeof(*v.data())); std::memcpy(v.data(), p.data(), p.size()); return v; }
}
inline void void_or_throw() { std::string p; uint8_t t = port().next(p); if (t == THREW) { auto bar = p.find('|'); rethrow(p.substr(0, bar), p.substr(bar + 1)); } if (t != RETURNED_VOID) std::abort(); }
}  // namespace standin
extern int avl_rotations_standin();
#define avl_rotations (avl_rotations_standin())
template <class K> struct Node {
    standin::ObjectId self;
    K key_read() const { return standin::value_or_throw<K>(); }
    int height_read() const { return standin::value_or_throw<int>(); }
    const Node* left_read() const { auto id = standin::value_or_throw<uint64_t>(); return id ? new Node{{id}} : nullptr; }
    const Node* right_read() const { auto id = standin::value_or_throw<uint64_t>(); return id ? new Node{{id}} : nullptr; }
};
template <class K> class AVL {
public:
    standin::ObjectId self;
    class iterator {
    public:
        standin::ObjectId self;
        const K& operator*() const { static thread_local K v; v = standin::value_or_throw<K>(); return v; }
        iterator& operator++() { standin::void_or_throw(); return *this; }
        bool operator!=(const iterator& o) const { return standin::value_or_throw<bool>(); }
        bool operator==(const iterator& o) const { return standin::value_or_throw<bool>(); }
    };
    AVL() { self.id = standin::value_or_throw<uint64_t>(); }
    AVL(const AVL& other) { self.id = standin::value_or_throw<uint64_t>(); }
    ~AVL() { standin::void_or_throw(); }
    void insert(const K& key) { standin::void_or_throw(); }
    bool remove(const K& key) { return standin::value_or_throw<bool>(); }
    bool contains(const K& key) const { return standin::value_or_throw<bool>(); }
    std::size_t size() const { return standin::value_or_throw<std::size_t>(); }
    int height() const { return standin::value_or_throw<int>(); }
    bool empty() const { return standin::value_or_throw<bool>(); }
    const K& min() const { static thread_local K v; v = standin::value_or_throw<K>(); return v; }
    std::vector<K> inorder() const { return standin::value_or_throw<std::vector<K>>(); }
    const Node<K>* root() const { auto id = standin::value_or_throw<uint64_t>(); return id ? new Node<K>{{id}} : nullptr; }
    explicit operator bool() const { return standin::value_or_throw<bool>(); }
    iterator begin() const { iterator it; it.self.id = standin::value_or_throw<uint64_t>(); return it; }
    iterator end() const { iterator it; it.self.id = standin::value_or_throw<uint64_t>(); return it; }
    template <class F> void for_each(F visit) const {
        for (;;) { std::string p; uint8_t t = standin::port().next(p);
            if (t == standin::CALLED) { K k; std::memcpy(&k, p.data(), sizeof k); visit(k); continue; }
            if (t == standin::RETURNED_VOID) return; std::abort(); } }
    void visit(const std::function<void(const K&)>& f) const { for_each(f); }
    static int max_height(std::size_t n) { return standin::value_or_throw<int>(); }
};
template <class K> std::ostream& operator<<(std::ostream& out, const AVL<K>& t) { auto s = standin::value_or_throw<std::string>(); return out << s; }
class Interpreter {
public:
    standin::ObjectId self;
    std::string run(const std::string& line) { return standin::value_or_throw<std::string>(); }
    int commands() const { return standin::value_or_throw<int>(); }
};
inline std::string describe_0(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_1(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_2(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_3(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_4(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_5(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_6(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_7(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_8(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_9(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_10(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_11(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_12(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_13(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_14(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_15(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_16(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_17(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_18(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_19(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_20(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_21(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_22(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_23(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_24(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_25(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_26(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_27(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_28(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_29(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_30(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_31(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_32(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_33(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_34(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_35(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_36(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_37(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_38(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_39(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_40(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_41(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_42(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_43(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_44(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_45(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_46(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_47(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_48(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_49(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_50(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_51(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_52(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_53(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_54(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_55(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_56(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_57(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_58(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_59(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_60(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_61(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_62(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_63(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_64(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_65(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_66(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_67(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_68(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_69(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_70(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_71(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_72(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_73(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_74(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_75(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_76(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_77(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_78(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_79(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_80(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_81(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_82(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_83(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_84(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_85(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_86(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_87(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_88(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_89(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_90(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_91(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_92(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_93(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_94(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_95(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_96(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_97(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_98(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_99(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_100(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_101(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_102(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_103(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_104(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_105(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_106(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_107(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_108(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_109(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_110(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_111(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_112(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_113(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_114(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_115(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_116(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_117(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_118(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_119(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
inline std::string describe_120(const std::vector<int>& v) { std::string s = "["; for (std::size_t j = 0; j < v.size(); j++) s += (j ? " " : "") + std::to_string(v[j]); return s + "]"; }
