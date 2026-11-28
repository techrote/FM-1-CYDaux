#pragma once
#include <stdint.h>
#include <string.h>

/* Transport-neutral Chronomorph edit correlation, not a CY1 wire format.
 * Serialized by the companion owner. Receipts are event-time, never telemetry.
 * One tracker per endpoint lifetime; no automatic replay or canonical echo. */
#define CYD_CHRONO_EDIT_CAPACITY 8u
typedef enum { CYD_CHRONO_MACRO, CYD_CHRONO_PATTERN } CydChronoEditKind;
typedef struct {
    uint32_t request;
    uint16_t mask;
    uint8_t kind, index, code, length;
} CydChronoEdit;
typedef struct {
    CydChronoEdit pending[CYD_CHRONO_EDIT_CAPACITY];
    uint32_t generation, next;
    uint8_t live, count;
} CydChronoEditSession;

static inline void cyd_chrono_edit_cancel_all(CydChronoEditSession *s) {
    s->count=0;
}
static inline int cyd_chrono_edit_open(CydChronoEditSession *s, uint32_t generation) {
    if(s->live || !generation || generation<=s->generation) return 0;
    s->generation=generation; s->next=0; s->live=1; s->count=0;
    return 1;
}
static inline void cyd_chrono_edit_close(CydChronoEditSession *s) {
    s->live=0; cyd_chrono_edit_cancel_all(s);
}
static inline int cyd_chrono_edit_begin(CydChronoEditSession *s, unsigned kind,
        unsigned index, unsigned code, unsigned length, unsigned mask, CydChronoEdit *out) {
    if(!s->live || !out || index>=3u || s->count>=CYD_CHRONO_EDIT_CAPACITY || s->next==UINT32_MAX) return 0;
    if(kind==CYD_CHRONO_MACRO) {
        if(code>127u || length || mask) return 0;
    } else if(kind==CYD_CHRONO_PATTERN) {
        if(code || length<1u || length>16u || mask>=(UINT32_C(1)<<length)) return 0;
    } else return 0;
    CydChronoEdit e;
    memset(&e,0,sizeof e);
    e.request=++s->next; e.kind=(uint8_t)kind; e.index=(uint8_t)index;
    e.code=(uint8_t)code; e.length=(uint8_t)length; e.mask=(uint16_t)mask;
    s->pending[s->count++]=e; *out=e;
    return 1;
}
/* Use for producer rejection or a validated applied receipt, never queue admission.
 * Returned original intent is for correlation only, not a new mutation. */
static inline int cyd_chrono_edit_retire(CydChronoEditSession *s, uint32_t generation,
        uint32_t request, unsigned kind, unsigned index, CydChronoEdit *out) {
    if(!s->live || generation!=s->generation || !request || !out) return 0;
    for(unsigned i=0;i<s->count;i++) {
        CydChronoEdit e=s->pending[i];
        if(e.request!=request) continue;
        if(e.kind!=kind || e.index!=index) return 0;
        *out=e;
        for(unsigned j=i+1;j<s->count;j++) s->pending[j-1]=s->pending[j];
        --s->count; return 1;
    }
    return 0;
}
