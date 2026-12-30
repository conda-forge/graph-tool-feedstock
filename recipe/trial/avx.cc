// The stack must be aligned for AVX and AVX-512, also when vectors are passed
// by value and are saved around calls, which GCC does wrongly on Windows
#include <immintrin.h>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <malloc.h>
#include <vector>
#ifdef _WIN32
#include <windows.h>
#endif

#ifdef __AVX512F__
typedef __m512d vec;
#define SET _mm512_set1_pd
#define ADD _mm512_add_pd
#define LOAD _mm512_loadu_pd
#define STORE _mm512_storeu_pd
#else
typedef __m256d vec;
#define SET _mm256_set1_pd
#define ADD _mm256_add_pd
#define LOAD _mm256_loadu_pd
#define STORE _mm256_storeu_pd
#endif

static int bad = 0;

__attribute__((noinline)) void use(vec* p)
{
    bad += (uintptr_t(p) % alignof(vec)) != 0;
    asm volatile("" :: "r"(p) : "memory");
}

__attribute__((noinline)) vec by_value(vec a, vec b, vec c, vec d, vec e)
{
    vec x[2] = {ADD(a, b), ADD(ADD(c, d), e)};
    use(x);
    return ADD(x[0], x[1]);
}

__attribute__((noinline)) double other(double x) { return std::sin(x); }

__attribute__((noinline)) double spill(const double* p, int n)
{
    vec a = LOAD(p), b = LOAD(p + 1);
    double s = 0;

    for (int i = 0; i < n; ++i)
    {
        s += other(i);
        a = ADD(a, b);
        b = by_value(a, b, a, b, a);
    }

    double o[8];
    STORE(o, ADD(a, b));
    return s + o[0];
}

static bool supported()
{
#if defined(_WIN32) && defined(__AVX512F__)
    return IsProcessorFeaturePresent(PF_AVX512F_INSTRUCTIONS_AVAILABLE);
#elif defined(_WIN32)
    return IsProcessorFeaturePresent(PF_AVX2_INSTRUCTIONS_AVAILABLE);
#elif defined(__AVX512F__)
    return __builtin_cpu_supports("avx512f");
#else
    return __builtin_cpu_supports("avx2");
#endif
}

int main()
{
    if (!supported())
    {
        std::printf("not supported by this CPU, not tested\n");
        return 0;
    }

    double v[16];
    for (int i = 0; i < 16; ++i)
        v[i] = i;
    volatile double r = 0;

    // with different positions of the stack
    for (int k = 0; k < 8; ++k)
    {
        volatile char* q = (volatile char*)_alloca(16 * k + 8);
        q[0] = 0;
        r = r + spill(v, 5);
        #pragma omp parallel num_threads(4)
        spill(v, 5);
        std::vector<vec> w(k + 1, SET(1));
        use(w.data());
    }

    std::printf("vectors of %zu bytes: %s (%d misaligned)\n", sizeof(vec),
                bad ? "WRONG" : "ok", bad);
    return bad;
}
