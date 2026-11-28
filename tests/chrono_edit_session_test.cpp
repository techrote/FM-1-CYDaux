#include "fm1/chrono_edit_session.h"
#include <cassert>
#include <cstdio>
int main() {
    CydChronoEditSession s{};
    CydChronoEdit e{}, got{};
    assert(!cyd_chrono_edit_open(&s,0));
    assert(!cyd_chrono_edit_begin(&s,CYD_CHRONO_MACRO,0,127,0,0,&e));
    assert(cyd_chrono_edit_open(&s,1));
    assert(!cyd_chrono_edit_open(&s,2));
    assert(!cyd_chrono_edit_begin(&s,CYD_CHRONO_MACRO,0,128,0,0,&e));
    assert(!cyd_chrono_edit_begin(&s,CYD_CHRONO_PATTERN,0,0,16,65536,&e));
    assert(!cyd_chrono_edit_begin(&s,CYD_CHRONO_PATTERN,0,0,0,0,&e));
    assert(!cyd_chrono_edit_begin(&s,CYD_CHRONO_PATTERN,3,0,16,65535,&e));
    for(unsigned k=0;k<256;k++) {
        for(unsigned i=0;i<8;i++) {
            assert(cyd_chrono_edit_begin(&s,i%2, i%3,i%2?0:k%128,i%2?16:0,i%2?65535:0,&e));
            assert(e.request==k*8+i+1);
        }
        assert(!cyd_chrono_edit_begin(&s,CYD_CHRONO_MACRO,0,0,0,0,&e));
        for(int i=7;i>=0;i--) {
            unsigned token=k*8+unsigned(i)+1;
            assert(!cyd_chrono_edit_retire(&s,2,token,i%2,i%3,&got));
            assert(!cyd_chrono_edit_retire(&s,1,token,i%2,(i+1)%3,&got));
            assert(cyd_chrono_edit_retire(&s,1,token,i%2,i%3,&got));
            assert(got.code==(i%2?0:k%128) && got.mask==(i%2?65535:0));
            assert(!cyd_chrono_edit_retire(&s,1,token,i%2,i%3,&got));
        }
        assert(s.count==0);
    }
    assert(cyd_chrono_edit_begin(&s,CYD_CHRONO_MACRO,0,4,0,0,&e));
    const auto retired=e.request;
    cyd_chrono_edit_cancel_all(&s);
    assert(!cyd_chrono_edit_retire(&s,1,retired,0,0,&got));
    assert(cyd_chrono_edit_begin(&s,CYD_CHRONO_MACRO,0,4,0,0,&e) && e.request>retired);
    cyd_chrono_edit_close(&s);
    assert(!cyd_chrono_edit_open(&s,1));
    assert(cyd_chrono_edit_open(&s,2));
    assert(cyd_chrono_edit_begin(&s,CYD_CHRONO_MACRO,0,4,0,0,&e) && e.request==1);
    assert(!cyd_chrono_edit_retire(&s,1,1,0,0,&got));
    assert(cyd_chrono_edit_retire(&s,2,1,0,0,&got));
    s.next=UINT32_MAX;
    assert(!cyd_chrono_edit_begin(&s,CYD_CHRONO_MACRO,0,0,0,0,&e));
    std::printf("2048 bounded edit correlations, cancellation and generation rollover refusal PASS; tracker %zu bytes\n",sizeof s);
}
