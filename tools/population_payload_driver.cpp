// Test bridge to the actual C++ candidate controller payload implementation.
#include "fm1/population_payload.hpp"
#include <algorithm>
#include <iterator>
using namespace fm1::population;
extern "C" {
int controller_scalar(unsigned id,unsigned value,unsigned* native){
    return native && scalarValue(id,value,*native);
}
int controller_default(unsigned source,unsigned kind,unsigned revision,unsigned reference,
                       unsigned style,unsigned pitch,unsigned rate,unsigned owner,uint8_t* out){
    if(!out || source>255 || kind>255 || revision>65535 || reference>65535) return 0;
    Event event{1,uint8_t(source),uint8_t(kind),2,1,uint16_t(revision),uint16_t(reference)};
    DefaultPayload p{};
    if(!encodeDefault(event,style,pitch,rate,owner,p))return 0;
    std::copy(p.begin(),p.end(),out);return 1;
}
int controller_canonical(const uint8_t* p,size_t n,unsigned source,uint32_t* out){
    if(!out)return -1;
    Canonical c{};
    const auto result=decodeCanonical(p,n,source,c);
    if(result==CanonicalResult::Present){
        const uint32_t v[]={c.active,c.event.version,c.event.source,c.event.kind,c.event.urgency,
                            c.event.certainty,c.event.revision,c.event.reference};
        std::copy(std::begin(v),std::end(v),out);
    }
    return static_cast<int>(result);
}
}
