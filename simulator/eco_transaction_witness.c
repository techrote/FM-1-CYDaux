/* Cross-repository LOCAL component witness, not wire or target firmware. */
#include "fm1/eco_edit_session.h"
#include "ecophon_transaction.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define N 4410u
static int32_t pcm[2*N], reference[2*N];
static EcoPanelQueue q;
static EcoPanelRuntime r;
static EcoTransaction tx;
static CydEcoEditSession s;
static void boundary(unsigned n){memset(pcm,0,sizeof pcm);eco_panel_boundary(&q,&r,pcm,n);}
static void panel(unsigned flag){assert(eco_panel_submit(&q,&(EcoPanelEvent){.flags=flag}));}
static EcoTxResult submit(CydEcoEdit e){
    return eco_tx_submit(&tx,&q,e.peer,e.ticket,e.fertility,e.sharing,e.pressure,
                         e.intent==CYD_ECO_TAKEOVER?ECO_MAP_TAKEOVER:ECO_MAP_SET);
}
static CydEcoOutcome outcome(EcoTxResult a){
    switch(a){
    case ECO_TX_BUSY:return CYD_ECO_BUSY;case ECO_TX_PENDING:return CYD_ECO_QUEUED;
    case ECO_TX_APPLIED:return CYD_ECO_APPLIED;case ECO_TX_UNCHANGED:return CYD_ECO_UNCHANGED;
    case ECO_TX_REFUSED:return CYD_ECO_REFUSED;case ECO_TX_HOME:return CYD_ECO_HOME;
    case ECO_TX_RETIRED:return CYD_ECO_RETIRED;default:return CYD_ECO_INVALID;
    }
}
static int deliver(CydEcoEdit e,EcoTxResult a){return cyd_eco_result(&s,e.generation,e.peer,e.ticket,outcome(a));}
static CydEcoEdit begin(const unsigned *x,CydEcoIntent intent){
    CydEcoEdit e;assert(cyd_eco_begin(&s,x[0],x[1],x[2],intent));assert(cyd_eco_take(&s,&e));return e;
}
static void pending(CydEcoEdit e){assert(submit(e)==ECO_TX_PENDING);assert(deliver(e,ECO_TX_PENDING)==1);assert(!cyd_eco_ack_request(&s,&e));}
static void terminal(CydEcoEdit e,EcoTxResult want){
    assert(eco_tx_poll(&tx,&q,e.peer,e.ticket)==want);assert(deliver(e,want)==1);
    assert(s.phase==CYD_ECO_ACK_WAIT&&s.terminal==outcome(want));
}
static void ack(CydEcoEdit e){
    CydEcoEdit a;assert(cyd_eco_ack_request(&s,&a));assert(a.ticket==e.ticket&&a.peer==e.peer&&a.generation==e.generation);
    assert(eco_tx_ack(&tx,&q,a.peer,a.ticket));
    /* Lost acknowledgement reply: resend acknowledgement only, not mutation. */
    assert(eco_tx_ack(&tx,&q,a.peer,a.ticket));
    assert(cyd_eco_ack_confirm(&s,a.generation,a.peer,a.ticket));
    assert(!deliver(e,ECO_TX_APPLIED));
}
static void match(const unsigned *x){EcoTargetView v=eco_target_view(&r.target);assert(v.fertility==x[0]&&v.sharing==x[1]&&v.pressure==x[2]);}
static unsigned nonzero(void){unsigned nz=0;for(unsigned i=0;i<2*N;++i)nz+=pcm[i]!=0;return nz;}
int main(void){
    unsigned dry[3],rain[3];assert(scanf("%u%u%u%u%u%u",dry,dry+1,dry+2,rain,rain+1,rain+2)==6);
    panel(EP_PLAY);boundary(0);assert(cyd_eco_open(&s,101,eco_tx_open(&tx,&q)));
    for(unsigned i=0;i<ECO_PANEL_CAPACITY;++i)assert(eco_panel_submit(&q,&(EcoPanelEvent){.flags=EP_KEY,.pressure=40}));
    CydEcoEdit e=begin(dry,CYD_ECO_TAKEOVER),retry;
    assert(submit(e)==ECO_TX_BUSY);assert(deliver(e,ECO_TX_BUSY)==1);assert(cyd_eco_take(&s,&retry));
    assert(retry.ticket==e.ticket&&retry.intent==e.intent&&retry.fertility==e.fertility&&retry.sharing==e.sharing&&retry.pressure==e.pressure);
    boundary(0);pending(retry);assert(!cyd_eco_take(&s,&retry));assert(eco_target_view(&r.target).fertility!=dry[0]);
    boundary(0);match(dry);terminal(e,ECO_TX_APPLIED);assert(!cyd_eco_begin(&s,rain[0],rain[1],rain[2],CYD_ECO_TAKEOVER));ack(e);
    for(unsigned i=0;i<3;++i)panel(EP_SEQ);
    boundary(0);assert(eco_target_mode(&r.target)==ECO_AUTO_ARC);
    e=begin(dry,CYD_ECO_SET);pending(e);boundary(0);terminal(e,ECO_TX_UNCHANGED);assert(eco_target_mode(&r.target)==ECO_AUTO_ARC);ack(e);
    e=begin(dry,CYD_ECO_TAKEOVER);pending(e);boundary(0);terminal(e,ECO_TX_APPLIED);match(dry);assert(eco_target_mode(&r.target)==ECO_AUTO_HOLD);
    // A lost terminal response is observable from the target without a second mutation.
    // A subsequent panel-started Arc must survive duplicate old TAKEOVER observations.
    for(unsigned i=0;i<3;++i)panel(EP_SEQ);
    boundary(0);assert(eco_target_mode(&r.target)==ECO_AUTO_ARC);
    EcoPanelRuntime rr=r;EcoPanelQueue rq={0};
    for(unsigned i=0;i<100;++i){assert(submit(e)==ECO_TX_APPLIED);assert(deliver(e,ECO_TX_APPLIED)==2);}
    boundary(N);eco_panel_boundary(&rq,&rr,reference,N);assert(!memcmp(pcm,reference,sizeof pcm));unsigned nz=nonzero();assert(nz);ack(e);
    EcoTargetView before=eco_target_view(&r.target);
    e=begin(rain,CYD_ECO_TAKEOVER);pending(e);boundary(0);terminal(e,ECO_TX_APPLIED);match(rain);
    EcoTargetView after=eco_target_view(&r.target);assert(after.mode==ECO_AUTO_HOLD&&after.ticks==before.ticks&&after.playing==before.playing&&!memcmp(after.resource,before.resource,sizeof after.resource));ack(e);
    boundary(N);unsigned rain_nz=nonzero();assert(rain_nz);
    // Disconnect a pending edit, drain target receipt, keep panel-owned sound.
    e=begin(dry,CYD_ECO_TAKEOVER);pending(e);cyd_eco_close(&s);assert(eco_tx_close(&tx,&q,e.peer));assert(eco_panel_receipt(&q).state==ECO_RECEIPT_NONE);
    boundary(0);match(rain);assert(eco_target_view(&r.target).playing);
    assert(cyd_eco_open(&s,102,eco_tx_open(&tx,&q)));CydEcoEdit old=e;
    e=begin(dry,CYD_ECO_TAKEOVER);assert(e.ticket==1);assert(!deliver(old,ECO_TX_APPLIED));assert(submit(old)==ECO_TX_INVALID);pending(e);
    panel(EP_HOME);boundary(N);terminal(e,ECO_TX_HOME);assert(!nonzero());ack(e);
    e=begin(dry,CYD_ECO_TAKEOVER);pending(e);boundary(N);terminal(e,ECO_TX_REFUSED);match(rain);assert(!nonzero());ack(e);
    assert(eco_tx_close(&tx,&q,e.peer));cyd_eco_close(&s);
    printf("PASS real target component: BUSY same-ticket, SET/TAKEOVER, 100 duplicate observations, %u exact PCM values (%u nonzero), rain %u nonzero, disconnect drain, stale generation, HOME and refused silence; tracker %zu bytes\n",2*N,nz,rain_nz,sizeof s);
    return 0;
}
