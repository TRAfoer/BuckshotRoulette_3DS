#include "game.h"
#include "stereo.h"
#include <assert.h>
int main(void){
 (void)setup;(void)update;
 Game g={.screen=ENTRY};
 assert(stereoLevel(NAN)==0 && stereoLevel(0)==0 && stereoLevel(1.25f)==1);
 assert(stereoFocus(&g,&sockets[S_HEALTH])==10);
 g.pillTime=120;
 for(int stage=1;stage<=2;stage++){
  g.pillStage=stage;float prev=1;
  for(unsigned t=0;t<=126;t++){
   g.now=g.pillTime+t;
   float a=stereoStrength(&g,1.f);
   assert(a<=prev&&a>=.45f&&prev-a<.047f);
   assert(stereoStrength(&g,.5f)==a*.5f&&stereoStrength(&g,0.f)==0.f);
   if(t<=42)assert(a==1.f);
   if(t>=60)assert(a==.45f);
   prev=a;
  }
 }
 g.pillStage=3;assert(stereoStrength(&g,1.f)==1.f);
 g.screen=ENDING;assert(stereoFocus(&g,&sockets[S_HOME])==1.45f);
 g.screen=COUNTER;assert(stereoFocus(&g,&sockets[S_HEALTH])==2.6f);
 g.screen=CONSOLE_SETUP;assert(stereoFocus(&g,&sockets[S_CONSOLE])==1.1f);
 for(int stage=SIGN;stage<=ENDING;stage++){
  g.screen=(Screen)stage;
  for(int a=S_HOME;a<S_PAD;a++){
   float prev=stereoFocus(&g,sockets+a);
   for(int t=0;t<=PAN_TICKS;t++){
    Lens v=pan(a,S_HEALTH,(unsigned)t);
    float z=stereoFocus(&g,&v);
    assert(z>=1.f&&z<=10.f&&isfinite(z));
    for(int s=0;s<=10;s++){
     float eye=stereoLevel(s*.1f)*1.5f/200.f;
     float far=400*eye*(z/4000-1),plane=400*eye*(z/z-1);
     assert(far>=-3&&far<=0&&plane==0);
    }
    if(stage!=ENDING&&t){
     Lens u=pan(a,S_HEALTH,(unsigned)t-1);
     V3 dir=sub(u.cam.eye,v.cam.eye);
     assert(fabsf(z-prev)<=sqrtf(dot(dir,dir))+.0001f);
    }
    prev=z;
   }
  }
 }
 g=(Game){.screen=CHOICE,.now=100};
 assert(!reuseTouchView(&g,true,1,255));
 assert(reuseTouchView(&g,true,1,255));
 g.focus=1;assert(!reuseTouchView(&g,true,1,255));
 assert(reuseTouchView(&g,true,1,255));
 assert(!reuseTouchView(&g,false,1,255));
 assert(!reuseTouchView(&g,true,1,255));
 assert(!reuseTouchView(&g,true,1.01f,255));
 assert(!reuseTouchView(&g,true,1,254));
 g.noticeUntil=105;assert(!reuseTouchView(&g,true,1,255));
 g.now=106;assert(!reuseTouchView(&g,true,1,255));
 assert(reuseTouchView(&g,true,1,255));
 g.view.inventory[0][2]=1;assert(!reuseTouchView(&g,true,1,255));
 assert(reuseTouchView(&g,true,1,255));
 g.origin++;assert(!reuseTouchView(&g,true,1,255));
 g.paused=true;assert(!reuseTouchView(&g,true,1,255));
 puts("Stereo projection, depth transitions, slider and touch invalidation OK");
}
