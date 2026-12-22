// A stand-in for the link runtime both programs include: buffered frames over fd 3.
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <type_traits>
#include <unistd.h>

namespace pedagog::link {
enum : uint8_t { RETURNED = 1, RETURNED_VOID, OBJECT, NUL, THREW, CALLED, FIELD, DECISION, ASK, ANSWER, DONE };
struct Port {
    int fd = 3;
    unsigned char out[65536]; size_t used = 0;
    unsigned char in[65536]; size_t start = 0, end = 0;
    void flush() { size_t o = 0; while (o < used) { ssize_t n = ::write(fd, out + o, used - o); if (n <= 0) std::abort(); o += size_t(n); } used = 0; }
    void frame(uint8_t t, const void* p, uint32_t n) {
        if (used + 5 + n > sizeof out) flush();
        std::memcpy(out + used, &n, 4); out[used + 4] = t; if (n) std::memcpy(out + used + 5, p, n); used += 5 + n;
    }
    void need(size_t n) {
        if (end - start >= n) return;
        std::memmove(in, in + start, end - start); end -= start; start = 0;
        while (end < n) { ssize_t r = ::read(fd, in + end, sizeof in - end); if (r <= 0) std::abort(); end += size_t(r); }
    }
    uint8_t next(std::string& payload) {
        need(5); uint32_t n; std::memcpy(&n, in + start, 4); uint8_t t = in[start + 4];
        need(5 + n); payload.assign(reinterpret_cast<char*>(in + start + 5), n); start += 5 + n; return t;
    }
};
inline Port& port() { static Port p; return p; }

template <class T> void send(uint8_t type, const T& v) {
    if constexpr (std::is_arithmetic_v<T>) port().frame(type, &v, sizeof v);
    else port().frame(type, v.data(), uint32_t(v.size() * sizeof(*v.data())));
}
inline void send_void() { port().frame(RETURNED_VOID, nullptr, 0); }
inline void decision(int line, bool value) { int32_t d[2] = {line, value}; port().frame(DECISION, d, sizeof d); }

template <class T> T receive(uint8_t want) {
    std::string p;
    uint8_t t = port().next(p);
    if (t != want) std::abort();
    if constexpr (std::is_arithmetic_v<T>) { T v; std::memcpy(&v, p.data(), sizeof v); return v; }
    else { T v; v.resize(p.size() / sizeof(*v.data())); std::memcpy(v.data(), p.data(), p.size()); return v; }
}
}  // namespace pedagog::link
