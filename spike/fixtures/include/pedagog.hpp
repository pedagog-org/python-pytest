// A stand-in for pedagog.hpp, just enough for the test file to parse like the
// real one would: macros expand to calls the rewriter can find.
#pragma once
#include <cstddef>
#include <string>
#include <vector>

namespace pedagog {
struct option { const char* name; double value; const char* text; };
namespace options {
constexpr option points(double n) { return {"points", n, nullptr}; }
constexpr option number(const char* s) { return {"number", 0, s}; }
}  // namespace options
struct points_block {
    double n; const char* reason;
    explicit operator bool() const { return true; }
};
template <class A, class B>
bool expect_eq(const char* file, int line, const char* text, const A& a, const B& b,
               const char* message = nullptr) { return a == b; }
inline bool expect_true(const char* file, int line, const char* text, bool value,
                        const char* message = nullptr) { return value; }
std::vector<int> shuffled(int n, unsigned seed);
}  // namespace pedagog

#define PEDAGOG_CAT2(a, b) a##b
#define PEDAGOG_CAT(a, b) PEDAGOG_CAT2(a, b)
#define PEDAGOG_TEST(name, ...)                                                          \
    static void PEDAGOG_CAT(pedagog_test_, __LINE__)();                                \
    namespace { using namespace ::pedagog::options;                                    \
    constexpr ::pedagog::option PEDAGOG_CAT(pedagog_opts_, __LINE__)[] = {__VA_ARGS__}; } \
    static void PEDAGOG_CAT(pedagog_test_, __LINE__)()
#define POINTS(n, reason) if (::pedagog::points_block PEDAGOG_CAT(pedagog_pb_, __LINE__){n, reason}; true)
// Fully variadic, so commas inside braces (std::vector<int>{3, 5, 8}) reach the
// C++ parser intact; the rewriter takes the sides from the AST, not the macro.
#define EXPECT_EQ(...) ::pedagog::expect_eq(__FILE__, __LINE__, #__VA_ARGS__, __VA_ARGS__)
#define EXPECT_TRUE(...) ::pedagog::expect_true(__FILE__, __LINE__, #__VA_ARGS__, __VA_ARGS__)
using ::pedagog::shuffled;
