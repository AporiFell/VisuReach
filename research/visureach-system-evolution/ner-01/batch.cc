// NER-01 sealed research: batch exact PTS lookup, no pixels, labels, or evidence authority.
#include <algorithm>
#include <cstdint>
#include <ranges>
#include <utility>
#include <vector>
extern "C" int endpoint_join(
  const int64_t* starts, const int64_t* ids, int64_t n,
  const int64_t* queries, int64_t nq,
  int64_t* offsets, int64_t* out, int64_t cap) noexcept {
  if (!starts || !ids || !queries || !offsets || !out ||
      n<0 || n>50000 || nq<0 || nq>50000 || cap<0 || cap>1000000) return -1;
  try {
    auto refs=std::vector<std::pair<int64_t,int64_t>>();
    refs.reserve(n);
    for (int64_t i=0; i<n; ++i) refs.emplace_back(starts[i], ids[i]);
    // Original append ordinals determine peers within an endpoint.
    std::sort(refs.begin(), refs.end());
    std::vector<std::pair<decltype(refs.begin()), decltype(refs.begin())>> runs;
    runs.reserve(nq);
    int64_t total=0;
    for (int64_t q=0; q<nq; ++q) {
      const auto by_endpoint=[](const auto& a,const auto& b){return a.first<b.first;};
      auto [lo,hi]=std::equal_range(refs.begin(),refs.end(),
                                   std::pair{queries[q],int64_t(0)},by_endpoint);
      runs.emplace_back(lo,hi);
      total += hi-lo;
      if (total>cap) return -2; // No published output before capacity is proven.
    }
    int64_t written=0; offsets[0]=0;
    for (int64_t q=0; q<nq; ++q) {
      for (auto &[_,id]: std::ranges::subrange(runs[q].first,runs[q].second)) out[written++]=id;
      offsets[q+1]=written;
    }
    return 0;
  } catch (...) { return -3; }
}
