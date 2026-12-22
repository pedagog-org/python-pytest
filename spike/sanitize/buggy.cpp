// Deliberate bugs, one per argument, for checking sanitizer reports.
#include <climits>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

struct Node { int key; Node* next; };

static int heap_overflow() { int* a = new int[4]; int x = a[4]; delete[] a; return x; }
static int use_after_free() { int* a = new int[4]; delete[] a; return a[1]; }
static int stack_overflow(int i) { int a[4] = {1, 2, 3, 4}; return a[i]; }
static int signed_overflow(int x) { return x + 1; }
static int null_deref(Node* n) { return n->key; }
static int shift(int s) { return 1 << s; }
static int leak() { Node* n = new Node{1, nullptr}; n->next = new Node{2, nullptr}; n = nullptr; return 0; }
static int* volatile freed;  // volatile, or -O1 drops the malloc/free pair entirely
static int double_free() { freed = (int*)malloc(8); free(freed); free(freed); return 0; }
static int hog() {  // touches 400 MB, over the plan's 256 MiB default
    std::vector<char*> blocks;
    for (int i = 0; i < 400; i++) { blocks.push_back(new char[1 << 20]); std::memset(blocks.back(), 1, 1 << 20); }
    return blocks.size() == 400 ? 0 : 1;
}
static int vector_oob() { std::vector<int> v(3); return v.data()[3]; }

int main(int argc, char** argv) {
    std::string what = argc > 1 ? argv[1] : "";
    std::printf("running %s\n", what.c_str());
    std::fflush(stdout);
    if (what == "heap-overflow") return heap_overflow();
    if (what == "use-after-free") return use_after_free();
    if (what == "stack-overflow") return stack_overflow(argc + 3);
    if (what == "signed-overflow") return signed_overflow(INT_MAX - 1 + argc - 1);
    if (what == "null-deref") return null_deref(argc > 5 ? new Node{} : nullptr);
    if (what == "shift") return shift(argc + 31);
    if (what == "leak") return leak();
    if (what == "double-free") return double_free();
    if (what == "vector-oob") return vector_oob();
    if (what == "hog") return hog();
    std::printf("ok\n");
    return 0;
}
