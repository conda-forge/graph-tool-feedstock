// Two libraries that share types as the modules of graph-tool do
#pragma once
#include <any>
#include <atomic>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#ifdef BUILD_CORE
#define API __declspec(dllexport)
#else
#define API __declspec(dllimport)
#endif

#pragma GCC visibility push(default)

class API GraphException : public std::exception
{
public:
    GraphException(const std::string& error);
    virtual ~GraphException() throw();
    virtual const char* what() const throw();

protected:
    std::string _error;
};

template <class T>
struct pmap
{
    std::shared_ptr<std::vector<T>> s;
};

API std::any make_any();
API void do_throw();
API int count_threads();
extern API std::atomic<size_t> counter;

#pragma GCC visibility pop
