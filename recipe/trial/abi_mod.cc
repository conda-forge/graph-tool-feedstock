#include "abi.hh"
#include <cstdio>
#include <omp.h>

thread_local std::string buffer = "x";

static int bad = 0;

static void check(const char* what, bool ok)
{
    std::printf("%s: %s\n", what, ok ? "ok" : "WRONG");
    bad += !ok;
}

extern "C" __declspec(dllexport) int run()
{
    auto a = make_any();
    auto* p = std::any_cast<pmap<long double>>(&a);
    check("std::any across libraries", p != nullptr && p->s->at(2) == 1.5L);
    check("other type rejected", std::any_cast<pmap<double>>(&a) == nullptr);
    check("type_info ==", a.type() == typeid(pmap<long double>));
    std::printf("  (type_info at the same address: %d)\n",
                &a.type() == &typeid(pmap<long double>));

    bool caught = false;
    try
    {
        do_throw();
    }
    catch (std::exception& e)
    {
        caught = dynamic_cast<GraphException*>(&e) != nullptr;
    }
    check("exception across libraries", caught);

    counter++;
    check("exported variable", counter == 8);

    // The same OpenMP library must be used by both, so that a setting in one
    // of them is seen in the other
    omp_set_num_threads(3);
    check("threads set for the core", count_threads() == 3);
    long long sum = 0;
    #pragma omp parallel for schedule(runtime) reduction(+:sum)
    for (int i = 0; i < 1000; ++i)
        sum += i + (long long)(buffer.size()) - 1;
    check("parallel loop", sum == 499500);

    std::fflush(stdout);
    return bad;
}
