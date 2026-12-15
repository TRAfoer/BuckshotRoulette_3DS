#include "signature.h"
#include <assert.h>
#include <stdio.h>

static unsigned lights(const PlayWaiverFlow *w){
 unsigned mask=0;
 for(unsigned j=0;j<6;j++)if(signatureLamp(w,j))mask|=1u<<j;
 return mask;
}
int main(void){
 PlayWaiverFlow w={.phase=PLAY_WAIVER_READY};
 unsigned start=107;
 assert(!signatureTableReady(&w));
 assert(!signatureMarker(&w,start)&&!lights(&w));
 assert(play_waiver_pickup(&w,start));
 assert(!signatureTableReady(&w));
 assert(SIGN_MARKER_CHAR=='_'&&SIGN_MARKER_RGB==0xdbffb6);
 for(unsigned t=0;t<174;t++)assert(signatureMarker(&w,start+t)==(t%36>=18));
 play_waiver_advance(&w,start+174);
 assert(signatureTableReady(&w));
 assert(w.phase==PLAY_WAIVER_EDIT&&signatureMarker(&w,start+174));
 for(unsigned i=0;i<6;i++){
  assert(play_waiver_key(&w,i+2,start+174+i));
  assert(lights(&w)==(2u<<i)-1);
  assert(signatureMarker(&w,start+174+i)==(i<5));
 }
 assert(play_waiver_key(&w,1,start+198));
 assert(lights(&w)==31&&signatureMarker(&w,start+198));
 unsigned enter=start+201;
 assert(play_waiver_key(&w,0,enter));
 const unsigned off[]={15,26,36,46,56};
 for(unsigned t=0;t<=166;t++){
  play_waiver_advance(&w,enter+t);
  assert(signatureTableReady(&w));
  unsigned mask=0;
  for(unsigned i=0;i<5;i++)if(t<off[i])mask|=1u<<i;
  assert(lights(&w)==mask);
  assert(signatureMarker(&w,enter+t)==((201+t)%36>=18));
 }
 assert(w.phase==PLAY_WAIVER_RETURN&&w.origin==enter+77);
 assert(!signatureMarker(&w,w.origin+104));
 assert(!signatureMarker(&w,w.origin+125));
 play_waiver_advance(&w,w.origin+140);
 assert(w.phase==PLAY_WAIVER_DONE&&!signatureTableReady(&w));
 puts("Signature LEDs and entry marker passed");
}
