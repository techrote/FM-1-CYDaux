/* Owner-local cross-repository semantic fixture, not a wire producer. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "chrono_ingress.h"

static void audio(CmRuntime *r, int32_t *p, unsigned n) {
    memset(p, 0, 2u*n*sizeof *p);
    cm_runtime_audio(r,p,n);
}
static unsigned activity(const int32_t *p, unsigned n) {
    unsigned active=0;
    for(unsigned i=0;i<2u*n;i++)active+=(p[i]!=0);
    return active;
}
int main(void) {
    unsigned preset;
    assert(scanf("%u",&preset)==1 && preset<3);
    CmRuntime r={0}; CmIngress q={0};
    assert(cm_runtime_reset(&r,preset,1)==3);
    assert(cm_runtime_transport(&r,CM_ORIGIN_PANEL,CM_TRANSPORT_START)==CM_PERF_ACCEPT);
    assert(!cm_ingress_open(&q,CM_PERFORMANCE_VERSION+1));
    uint32_t g=cm_ingress_open(&q,CM_PERFORMANCE_VERSION);
    assert(g);
    unsigned k,a; int value; char op;
    unsigned macros=0, patterns=0, sounding=0, request=0;
    int32_t pcm[512],expected[512];
    while(scanf(" %c %u %u %d",&op,&k,&a,&value)==4) {
        CmIngressEvent e={.request=++request,.index=(uint8_t)k};
        CmIngressEditReceipt receipt={0};
        cm_state before=r.core;
        if(op=='K') {
            assert(k<3 && a<128);
            e.kind=CM_INGRESS_KNOB; e.code=(uint8_t)a;
        } else {
            assert(op=='P' && k<3 && a>=1 && a<=16 && value>=0 && (unsigned)value<(UINT32_C(1)<<a));
            e.kind=CM_INGRESS_PATTERN; e.length=(uint8_t)a; e.mask=(uint16_t)value;
        }
        assert(cm_ingress_submit(&q,g,&e));
        assert(!cm_ingress_submit(&q,g,&e));
        assert(!cm_ingress_take_edit(&q,g,&receipt));
        assert(!memcmp(&before,&r.core,sizeof before));
        assert(cm_ingress_drain(&q,&r)==1);
        assert(cm_ingress_take_edit(&q,g,&receipt));
        assert(receipt.generation==g && receipt.request==request && receipt.kind==e.kind && receipt.index==k);
        assert(receipt.result==CM_KNOB_CHANGED || receipt.result==CM_KNOB_UNCHANGED);
        if(op=='K') {
            const int lo[]={40,-60,0}, span[]={180,120,100};
            int old=k==0?before.bpm:k==1?before.warp:before.variation;
            assert(receipt.applied==value && value>=lo[k] && value<=lo[k]+span[k]);
            assert(receipt.canonical==((value-lo[k])*127+span[k]/2)/span[k]);
            assert(receipt.result==(old==value?CM_KNOB_UNCHANGED:CM_KNOB_CHANGED));
            assert(r.core.bpm==(k==0?value:before.bpm));
            assert(r.core.warp==(k==1?value:before.warp));
            assert(r.core.variation==(k==2?value:before.variation));
            macros++;
        } else {
            assert(receipt.length==a && receipt.mask==(unsigned)value);
            assert(r.core.lane[k].length==a && r.core.lane[k].mask==(unsigned)value);
            assert(receipt.result==(before.lane[k].length==a && before.lane[k].mask==(unsigned)value?CM_KNOB_UNCHANGED:CM_KNOB_CHANGED));
            assert(r.core.bpm==before.bpm && r.core.warp==before.warp && r.core.variation==before.variation);
            patterns++;
        }
        for(unsigned i=0;i<3;i++) {
            assert(r.core.lane[i].clock==before.lane[i].clock);
            if(op=='K' || i!=k) {
                assert(r.core.lane[i].length==before.lane[i].length);
                assert(r.core.lane[i].mask==before.lane[i].mask);
            }
        }
        assert(r.owner==CM_OWNER_PANEL && r.core.playing);
        assert(!cm_ingress_take_edit(&q,g,&receipt));
        audio(&r,pcm,256); sounding+=activity(pcm,256);
    }
    assert(feof(stdin) && macros==384 && patterns==57 && sounding);
    /* Remote STOP and disconnect must preserve actual panel-owned PCM. */
    CmRuntime oracle=r;
    CmIngressEvent stop={.kind=CM_INGRESS_STOP}, panic={.kind=CM_INGRESS_PANIC};
    assert(cm_ingress_submit(&q,g,&stop));
    assert(cm_ingress_drain(&q,&r)==1);
    audio(&r,pcm,256); audio(&oracle,expected,256); assert(!memcmp(pcm,expected,sizeof pcm));
    assert(cm_ingress_close(&q,g));
    assert(!cm_ingress_submit(&q,g,&panic));
    assert(cm_ingress_drain(&q,&r)==1);
    audio(&r,pcm,256); audio(&oracle,expected,256); assert(!memcmp(pcm,expected,sizeof pcm));
    uint32_t fresh=cm_ingress_open(&q,CM_PERFORMANCE_VERSION);
    assert(fresh && fresh!=g && !cm_ingress_submit(&q,g,&panic));
    assert(cm_ingress_submit(&q,fresh,&panic));
    assert(cm_ingress_drain(&q,&r)==1);
    audio(&r,pcm,256); assert(!activity(pcm,256));
    printf("preset %u: %u macro receipts, %u pattern receipts, %u nonzero stereo samples; panel PCM preserved, Panic silent\n",preset,macros,patterns,sounding);
    return 0;
}
