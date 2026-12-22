// Q4: the runner/validator link over a Unix socketpair, with buffered, length-prefixed
// frames ([u32 payload length][u8 type][payload]). The parent is the validator, the forked
// child the runner.
//
//   bench oneway <messages> <payload bytes>   runner streams values, validator decodes all
//   bench ask <round trips>                   runner asks, flushes, waits; validator answers
//   bench mixed <calls> <ask every k>         a returned(value) per call, an ask every k calls
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>

#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>

namespace {

constexpr size_t kBuffer = 64 * 1024;

enum : uint8_t { RETURNED = 1, ASK = 2, ANSWER = 3, DONE = 4 };

struct Writer {
    int fd;
    size_t used = 0;
    unsigned char buf[kBuffer];
    void flush() {
        size_t off = 0;
        while (off < used) {
            ssize_t n = write(fd, buf + off, used - off);
            if (n <= 0) { perror("write"); std::exit(1); }
            off += size_t(n);
        }
        used = 0;
    }
    void frame(uint8_t type, const void* payload, uint32_t len) {
        if (used + 5 + len > kBuffer) flush();
        std::memcpy(buf + used, &len, 4);
        buf[used + 4] = type;
        std::memcpy(buf + used + 5, payload, len);
        used += 5 + len;
    }
};

struct Reader {
    int fd;
    size_t start = 0, end = 0;
    unsigned char buf[kBuffer];
    void need(size_t n) {
        if (end - start >= n) return;
        std::memmove(buf, buf + start, end - start);
        end -= start;
        start = 0;
        while (end < n) {
            ssize_t r = read(fd, buf + end, kBuffer - end);
            if (r <= 0) { std::fprintf(stderr, "read: link closed\n"); std::exit(1); }
            end += size_t(r);
        }
    }
    // Returns the type; payload points into the buffer until the next call.
    uint8_t next(const unsigned char*& payload, uint32_t& len) {
        need(5);
        std::memcpy(&len, buf + start, 4);
        uint8_t type = buf[start + 4];
        if (len > kBuffer - 5) { std::fprintf(stderr, "frame too large\n"); std::exit(1); }
        need(5 + len);
        payload = buf + start + 5;
        start += 5 + len;
        return type;
    }
};

double now() {
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 3) { std::fprintf(stderr, "usage: bench oneway N bytes | ask N | mixed N k\n"); return 2; }
    std::string mode = argv[1];
    long n = std::atol(argv[2]);
    long arg = argc > 3 ? std::atol(argv[3]) : 8;
    int sv[2];
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, sv) != 0) { perror("socketpair"); return 1; }

    pid_t pid = fork();
    if (pid == 0) {  // runner
        close(sv[0]);
        static Writer w{sv[1]};
        static Reader r{sv[1]};
        unsigned char payload[4096] = {};
        const unsigned char* p;
        uint32_t len;
        if (mode == "oneway") {
            for (long i = 0; i < n; i++) {
                std::memcpy(payload, &i, sizeof i);
                w.frame(RETURNED, payload, uint32_t(arg));
            }
        } else if (mode == "ask") {
            for (long i = 0; i < n; i++) {
                w.frame(ASK, &i, sizeof i);
                w.flush();  // the runner needs the answer before it can go on
                if (r.next(p, len) != ANSWER) return 1;
            }
        } else if (mode == "mixed") {
            for (long i = 0; i < n; i++) {
                w.frame(RETURNED, &i, sizeof i);
                if (arg > 0 && i % arg == arg - 1) {
                    w.frame(ASK, &i, sizeof i);
                    w.flush();
                    if (r.next(p, len) != ANSWER) return 1;
                }
            }
        }
        w.frame(DONE, nullptr, 0);
        w.flush();
        _exit(0);
    }

    close(sv[1]);
    static Writer w{sv[0]};
    static Reader r{sv[0]};
    const unsigned char* p;
    uint32_t len;
    long received = 0, asks = 0;
    uint64_t sum = 0;
    double t0 = now();
    for (;;) {
        uint8_t type = r.next(p, len);
        if (type == DONE) break;
        if (type == RETURNED) {
            int64_t v;
            std::memcpy(&v, p, sizeof v);
            sum += uint64_t(v);
            received++;
        } else if (type == ASK) {
            asks++;
            w.frame(ANSWER, p, len);
            w.flush();
        }
    }
    double secs = now() - t0;
    int status;
    waitpid(pid, &status, 0);
    std::printf("%-7s n=%-9ld arg=%-5ld %8.3f s  returned=%ld (%.2f M/s)  asks=%ld (%.0f/s)  sum=%llu\n",
                mode.c_str(), n, arg, secs, received, received / secs / 1e6, asks, asks / secs,
                (unsigned long long)sum);
    return 0;
}
