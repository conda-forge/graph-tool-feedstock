// The parts of the standard library of C++23 that graph-tool uses
#include <version>
#include <algorithm>
#include <any>
#include <atomic>
#include <bit>
#include <charconv>
#include <flat_map>
#include <flat_set>
#include <format>
#include <numeric>
#include <print>
#include <ranges>
#include <string_view>
#include <utility>
#include <vector>

int main()
{
    std::flat_map<int, double> m;
    m[3] = 1.5;
    std::flat_set<int> s{2, 1};
    std::vector<int> a{1, 2, 3}, b{4, 5, 6};
    int x = 0;

    for (auto [i, v] : std::views::enumerate(a))
        x += int(i) * v;

    for (auto [u, v] : std::views::zip(a, b))
        x += u * v;

    for (auto c : a | std::views::chunk(2))
        x += int(c.size());

    x += std::ranges::fold_left(a, 0, std::plus<>());

    double y = 1, z = 0;
    std::atomic_ref<double>(y).fetch_add(1);
    std::string_view t = "0.5";
    std::from_chars(t.data(), t.data() + t.size(), z);

    std::println("standard library {}, clang {}, _MSC_VER {}: {} {} {} {} {}",
                 _MSVC_STL_UPDATE, __clang_version__, _MSC_VER, x, m[3],
                 *s.begin(), y, z);
    std::println("sizeof: long {}, long double {}, wchar_t {}", sizeof(long),
                 sizeof(long double), sizeof(wchar_t));
}
