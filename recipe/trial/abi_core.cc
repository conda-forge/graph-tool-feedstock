#include "abi.hh"
#include <omp.h>

GraphException::GraphException(const std::string& error): _error(error) {}
GraphException::~GraphException() throw() {}
const char* GraphException::what() const throw() { return _error.c_str(); }

std::any make_any()
{
    return pmap<long double>{std::make_shared<std::vector<long double>>(3, 1.5L)};
}

void do_throw() { throw GraphException("from the core"); }

std::atomic<size_t> counter = 7;

int count_threads()
{
    int n = 0;
    #pragma omp parallel reduction(+:n)
    n++;
    return n;
}

extern "C" int not_exported() { return 1; }
