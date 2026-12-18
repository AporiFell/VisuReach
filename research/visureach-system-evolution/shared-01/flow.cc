// Diagnostic only. The Mat border and derivatives must stay in C++.
// Call once per bidirectional pair, with all points in their native order.
#include <opencv2/video/tracking.hpp>
#include <chrono>
#include <map>
#include <deque>
#include <cstdint>

using namespace cv;
using Key = std::pair<int,int>;
using Clock = std::chrono::steady_clock;
struct Bank {
    int capacity;
    std::map<Key, std::vector<Mat>> entries;
    std::deque<Key> fifo;
    int64_t builds = 0, hits = 0, nanos = 0;
    const std::vector<Mat>& prepare(int id, int w, Mat plane) {
        Key k{id,w};
        if (entries.count(k)) {
            ++hits;
            return entries.at(k);
        }
        if (int(entries.size()) == capacity) {
            entries.erase(fifo.front());
            fifo.pop_front();
        }
        auto t = Clock::now();
        auto &p = entries[k];
        buildOpticalFlowPyramid(plane,p,Size(w,w),2,true,BORDER_REFLECT_101,BORDER_CONSTANT,false);
        nanos += std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-t).count();
        fifo.push_back(k);
        ++builds;
        return p;
    }
};

extern "C" Bank* create_bank(int capacity) {
    try {
        setNumThreads(1);
        if (capacity < 0 || capacity == 1 || capacity > 128) return nullptr;
        return new Bank{capacity};
    } catch (...) { return nullptr; }
}
extern "C" void release_bank(Bank *b, int64_t *out) {
    out[0]=b->builds;
    out[1]=b->hits;
    out[2]=b->nanos;
    delete b;
}
extern "C" int run_pair(Bank *bank, int h, int w, int i, int j, int win, int n,
                        uchar *a, uchar *b, float *src, float *dst, uchar *ok, float *err,
                        float *rev, uchar *back) {
    try {
        Mat x(h,w,CV_8U,a), y(h,w,CV_8U,b);
        Mat p(n,1,CV_32FC2,src), q(n,1,CV_32FC2,dst), r(n,1,CV_32FC2,rev);
        Mat u(n,1,CV_8U,ok), v(n,1,CV_8U,back), e(n,1,CV_32F,err), unused;
        auto apply = [&](const auto &lhs, const auto &rhs) {
            calcOpticalFlowPyrLK(lhs,rhs,p,q,u,e,Size(win,win),2);
            calcOpticalFlowPyrLK(rhs,lhs,q,r,v,unused,Size(win,win),2);
        };
        if (bank->capacity) {
            // FIFO could evict lhs on an rhs miss. Shallow copies pin all levels.
            auto lhs=bank->prepare(i,win,x);
            auto rhs=bank->prepare(j,win,y);
            apply(lhs,rhs);
        } else apply(x,y);
        return 0;
    } catch (...) { return -1; }
}
