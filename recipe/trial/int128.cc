// The operations on integers of 128 bits, some of which are functions of the
// runtime library of the compiler
#include <cstdio>

int main()
{
    volatile long long p = 1000003, q = 998244353;
    __int128 a = __int128(p) * q * q;
    unsigned __int128 u = a;
    bool ok = (a / q == __int128(p) * q) && (a % q == 0) && (u / q % q == 0) &&
        (__int128(double(p) * 1e20) > a) && (double(a) > 9e23);
    std::printf("128 bits: %s\n", ok ? "ok" : "WRONG");
    return ok ? 0 : 1;
}
