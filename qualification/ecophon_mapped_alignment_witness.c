
#include "ecophon_panel_runtime.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define N 4410u
static int32_t pcm[2*N];
static void boundary(EcoPanelQueue *q,EcoPanelRuntime *r,unsigned n){
    memset(pcm,0,sizeof pcm); eco_panel_boundary(q,r,pcm,n);
}
static void submit(EcoPanelQueue *q,unsigned flags){
    assert(eco_panel_submit(q,&(EcoPanelEvent){.flags=flags}));
}
static int match(EcoTargetView v,const unsigned *x){
    return v.fertility==x[0]&&v.sharing==x[1]&&v.pressure==x[2];
}
static void state(const char *label,EcoPanelRuntime *r,unsigned n){
    EcoTargetView v=eco_target_view(&r->target); unsigned nz=0;
    for(unsigned i=0;i<2*n;++i)nz+=pcm[i]!=0;
    printf("{\"case\":\"%s\",\"fertility\":%u,\"sharing\":%u,\"pressure\":%u,"
           "\"mode\":%u,\"playing\":%u,\"running\":%u,\"ticks\":%u,\"nonzero\":%u}\n",
           label,v.fertility,v.sharing,v.pressure,v.mode,v.playing,v.running,v.ticks,nz);
}
int main(void){
    unsigned dry[3],rain[3];
    assert(scanf("%u%u%u%u%u%u",dry,dry+1,dry+2,rain,rain+1,rain+2)==6);
    EcoPanelQueue q={0}; EcoPanelRuntime r={0};
    submit(&q,EP_PLAY); boundary(&q,&r,0);
    assert(eco_panel_submit_environment(&q,dry[0],dry[1],dry[2])==ECO_MAP_QUEUED);
    assert(!match(eco_target_view(&r.target),dry));
    boundary(&q,&r,0); assert(match(eco_target_view(&r.target),dry));
    state("dry_applied",&r,0);
    for(unsigned i=0;i<3;++i)submit(&q,EP_SEQ);
    boundary(&q,&r,0); assert(eco_target_mode(&r.target)==ECO_AUTO_ARC);
    assert(eco_panel_submit_environment(&q,dry[0],dry[1],dry[2])==ECO_MAP_QUEUED);
    boundary(&q,&r,0); state("same_dry_boundary",&r,0);
    assert(eco_target_mode(&r.target)==ECO_AUTO_ARC);
    boundary(&q,&r,N); state("same_dry_audio",&r,N);
    assert(!match(eco_target_view(&r.target),dry));
    EcoTargetView before=eco_target_view(&r.target);
    assert(eco_panel_submit_environment(&q,rain[0],rain[1],rain[2])==ECO_MAP_QUEUED);
    assert(!match(eco_target_view(&r.target),rain));
    boundary(&q,&r,0); EcoTargetView after=eco_target_view(&r.target);
    assert(match(after,rain)&&after.mode==ECO_AUTO_HOLD&&after.ticks==before.ticks&&after.playing==before.playing);
    assert(!memcmp(before.resource,after.resource,sizeof before.resource));
    state("rain_applied",&r,0);
    boundary(&q,&r,N); state("rain_audio",&r,N);
    submit(&q,EP_HOME); boundary(&q,&r,N); state("home",&r,N);
    assert(!eco_target_view(&r.target).running);
    assert(eco_panel_submit_environment(&q,dry[0],dry[1],dry[2])==ECO_MAP_QUEUED);
    boundary(&q,&r,N); assert(match(eco_target_view(&r.target),rain));
    state("post_home_queued_not_applied",&r,N);
    return 0;
}
