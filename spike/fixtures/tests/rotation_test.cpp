// A realistic unit test file (tests/unit/rotation_test.cpp), modeled on the plan's AVL
// example. Lines ending in an "@c NAME: Kind" comment are the constructs the probe must find:
// a cursor of that kind starting on that line.
#include <pedagog.hpp>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
#include "avl.hpp"
#include "checks.hpp"

PEDAGOG_TEST("Rotations", points(8), number("1.2")) {
    POINTS(4, "right rotation") {
        AVL<int> t;                                               // @c class-template-var: VarDecl
        for (int k : {30, 20, 10}) t.insert(k);                   // @c range-for-test-data: CXXForRangeStmt
        EXPECT_EQ(t.root()->key, 20, "the root should be 20");    // @c field-read-in-check: MemberRefExpr
    }
    POINTS(4, "left-right rotation") {
        AVL<int> t;
        for (int k : {30, 10, 20}) t.insert(k);
        EXPECT_EQ(t.root()->key, 20);
        EXPECT_TRUE(is_avl(t.root()));                            // @c helper-call-in-check: CallExpr
    }
}

PEDAGOG_TEST("Iterators, printing and callbacks", points(6), number("1.3")) {
    AVL<int> t;
    for (int k : shuffled(20, 3)) t.insert(k);                    // @c call-in-range-init: CallExpr
    int prev = -1;
    bool sorted = true;
    for (int k : t) {                                             // @c range-for-student: CXXForRangeStmt
        sorted = sorted && prev < k;                              // @c and-and: BinaryOperator
        prev = k;
    }
    EXPECT_TRUE(sorted);
    int seen = 0;
    for (auto it = t.begin(); it != t.end(); ++it) seen += *it;   // @c iterator-ne: CallExpr
    EXPECT_EQ(seen, 210);
    std::ostringstream out;
    out << t;                                                     // @c operator-shift: CallExpr
    EXPECT_EQ(out.str(), "[1 2 3]");
    auto n = t.size();                                            // @c auto-from-call: VarDecl
    auto it = t.begin();                                          // @c auto-iterator: VarDecl
    const char* shape = t.height() > 4 ? "tall" : "short";        // @c conditional: ConditionalOperator
    EXPECT_EQ(std::string(shape), "short");
    int visited = 0;
    t.for_each([&](const int& k) { visited += k; });              // @c lambda-template-callback: LambdaExpr
    t.visit([&visited](const int& k) { EXPECT_TRUE(k > 0); visited -= k; });  // @c lambda-function-callback: LambdaExpr
    EXPECT_EQ(visited, 0);
    switch (t.size() % 3) {                                       // @c switch: SwitchStmt
    case 0:                                                       // @c case: CaseStmt
        EXPECT_EQ(n, 21u);
        break;
    default:
        EXPECT_TRUE(t.contains(5) || t.empty());                  // @c or-or-in-check: BinaryOperator
    }
    AVL<int> empty;
    bool caught = false;
    try {                                                         // @c try: CXXTryStmt
        (void)empty.min();
    } catch (const std::out_of_range& e) {                        // @c catch: CXXCatchStmt
        caught = true;
    }
    EXPECT_TRUE(caught);
    EXPECT_EQ(leftmost_key(t.root()), 1);                         // @c nontemplate-helper-in-check: CallExpr
    EXPECT_EQ(t.size(), 20u);                                     // @c call-in-check: CallExpr
    if (t) seen++;                                                // @c explicit-bool: IfStmt
    AVL<int> copy = t;                                            // @c copy-construct: VarDecl
    EXPECT_EQ(AVL<int>::max_height(20), 6);                       // @c static-member: CallExpr
    EXPECT_EQ(avl_rotations, 3);                                  // @c extern-global: DeclRefExpr
    Interpreter in;                                               // @c plain-class: VarDecl
    EXPECT_EQ(in.run("insert 5"), "ok");                          // @c plain-class-call: CallExpr
    std::vector<int> keys = t.inorder();
    EXPECT_EQ(keys, std::vector<int>{3, 5, 8});
    visited += t.empty() ? 1 : static_cast<int>(*it);              // @c compound-assign: CompoundAssignOperator
}
