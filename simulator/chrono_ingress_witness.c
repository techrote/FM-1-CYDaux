/* Owner-local cross-repository semantic fixture, not a wire producer. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "chrono_ingress.h"
#include "../include/fm1/chrono_edit_session.h"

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
    CydChronoEditSession tracker={0};
    assert(cyd_chrono_edit_open(&tracker,g));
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
        CydChronoEdit intent, retired;
        unsigned kind=op=='K'?CYD_CHRONO_MACRO:CYD_CHRONO_PATTERN;
        assert(cyd_chrono_edit_begin(&tracker,kind,k,e.code,e.length,e.mask,&intent));
        assert(intent.request==e.request);
        assert(cm_ingress_submit(&q,g,&e));
        assert(!cm_ingress_submit(&q,g,&e));
        assert(!cm_ingress_take_edit(&q,g,&receipt));
        assert(tracker.count==1);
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
        assert(cyd_chrono_edit_retire(&tracker,receipt.generation,receipt.request,kind,receipt.index,&retired));
        assert(retired.request==intent.request && retired.code==intent.code && retired.mask==intent.mask);
        assert(!tracker.count);
        assert(!cm_ingress_take_edit(&q,g,&receipt));
        audio(&r,pcm,256); sounding+=activity(pcm,256);
    }
    assert(feof(stdin) && macros==384 && patterns==57 && sounding);
    /* Eight independent edits applied in one boundary. Receipts retain
     * event-time values even when later edits overwrite the same control. */
    CydChronoEdit batch[8], retired;
    CmIngressEditReceipt receipt;
    for(unsigned i=0;i<8;i++) {
        unsigned code=(i&2u)?127u:0u;
        unsigned mask=(i&2u)?65535u:1u;
        unsigned kind=i%2?CYD_CHRONO_PATTERN:CYD_CHRONO_MACRO;
        assert(cyd_chrono_edit_begin(&tracker,kind,0,i%2?0:code,i%2?16:0,i%2?mask:0,&batch[i]));
        CmIngressEvent e={.request=batch[i].request,.index=0,
            .kind=i%2?CM_INGRESS_PATTERN:CM_INGRESS_KNOB,
            .code=batch[i].code,.length=batch[i].length,.mask=batch[i].mask};
        assert(cm_ingress_submit(&q,g,&e));
    }
    assert(!cyd_chrono_edit_begin(&tracker,CYD_CHRONO_MACRO,0,64,0,0,&retired));
    assert(!cm_ingress_take_edit(&q,g,&receipt));
    assert(cm_ingress_drain(&q,&r)==8);
    assert(r.core.bpm==220 && r.core.lane[0].mask==65535);
    for(unsigned i=0;i<8;i++) {
        assert(cm_ingress_take_edit(&q,g,&receipt));
        assert(receipt.request==batch[i].request && receipt.index==0);
        assert(receipt.result==CM_KNOB_CHANGED || receipt.result==CM_KNOB_UNCHANGED);
        if(i%2) {
            assert(receipt.kind==CM_INGRESS_PATTERN && receipt.length==16 && receipt.mask==batch[i].mask);
        } else {
            assert(receipt.kind==CM_INGRESS_KNOB && receipt.canonical==batch[i].code);
            assert(receipt.applied==(batch[i].code?220:40));
        }
        assert(cyd_chrono_edit_retire(&tracker,receipt.generation,receipt.request,batch[i].kind,receipt.index,&retired));
    }
    assert(!tracker.count && !cm_ingress_take_edit(&q,g,&receipt));
    printf("8 pipelined applied edit receipts: event-time values retained\n");
    /* Remote STOP and disconnect must preserve actual panel-owned PCM. */
    CmRuntime oracle=r;
    CmIngressEvent stop={.kind=CM_INGRESS_STOP}, panic={.kind=CM_INGRESS_PANIC};
    assert(cm_ingress_submit(&q,g,&stop));
    assert(cm_ingress_drain(&q,&r)==1);
    audio(&r,pcm,256); audio(&oracle,expected,256); assert(!memcmp(pcm,expected,sizeof pcm));
    assert(cm_ingress_close(&q,g));
    cyd_chrono_edit_close(&tracker);
    assert(!cm_ingress_submit(&q,g,&panic));
    assert(cm_ingress_drain(&q,&r)==1);
    audio(&r,pcm,256); audio(&oracle,expected,256); assert(!memcmp(pcm,expected,sizeof pcm));
    uint32_t fresh=cm_ingress_open(&q,CM_PERFORMANCE_VERSION);
    assert(fresh && fresh!=g && !cm_ingress_submit(&q,g,&panic));
    assert(cyd_chrono_edit_open(&tracker,fresh));
    assert(cm_ingress_submit(&q,fresh,&panic));
    assert(cm_ingress_drain(&q,&r)==1);
    audio(&r,pcm,256); assert(!activity(pcm,256));
    printf("preset %u: %u macro receipts, %u pattern receipts, %u nonzero stereo samples; panel PCM preserved, Panic silent\n",preset,macros,patterns,sounding);
    return 0;
}
