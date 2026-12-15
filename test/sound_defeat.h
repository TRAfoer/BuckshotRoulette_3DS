// The terminal cut is distinct from the nonfatal revival. Exercise both
// entrance effects, a rescue in each batch, heaven, and the endless reset.
static void expectReturnMusic(const char *file){
 FILE *fp=fopen(file,"rb");assert(fp);
 s16 buf[CHUNK];
 assert(fread(buf,sizeof *buf,CHUNK,fp)==CHUNK);fclose(fp);
 assert(audio.music&&audio.submitted>=CHUNK&&!memcmp(audio.pcm,buf,sizeof buf));
}
static void testDefeatAudio(void){
 for(unsigned step=1;step<=9;step++)for(int route=0;route<4;route++){
  Game s={.screen=MENU,.volume=10,.mode=route==3};
  strcpy(s.name,"ALICE");s.view.major_round=route%3;
  heard(&s,10,-1);s.screen=CHOICE;heard(&s,12,-1);
  heard(&s,400,PA_SFX_HEARTBEAT_EFFECT2);assert(gain[0]>0&&channelFor(80)>0);
  s.screen=DEFEAT;s.origin=UINT32_MAX-116;
  unsigned before=resets[MUSIC_CH],heartbeat=resets[MOTOR_CH];
  int loss=step&1?146:112;
  heard(&s,s.origin,loss);
  assert(resets[MUSIC_CH]==before+1&&resets[MOTOR_CH]==heartbeat&&!lowpass);
  int ch=channelFor(loss);
  assert(ch>0&&audio.voices[ch-1].limit==(loss==146?1764u:11025u));
  unsigned hits=cleared[ch];
  for(unsigned t=step;t<LOSS_BLACK;t+=step){
   heard(&s,s.origin+t,t==step?loss:-1);
   assert(!audio.music&&!gain[0]&&audio.quiet&&!musicElapsedMs(&s));
   assert(channelFor(48)<0&&channelFor(80)<0&&hits==cleared[ch]);
  }
  s.origin+=LOSS_BLACK;
  if(route<2){
   s.screen=RESCUE;
   unsigned started=0,shocks=0;
   for(unsigned t=0;t<RESCUE_READY;t+=step){
    heard(&s,s.origin+t,-1);
    assert(channelFor(loss)<0&&channelFor(80)<0&&!audio.reviving);
    if(t<90)assert(channelFor(48)<0);
    else if(t-90<step){int speaker=channelFor(48);assert(speaker>0);shocks=cleared[speaker];}
    else assert(channelFor(48)>0&&cleared[channelFor(48)]==shocks);
    if(t<141)assert(!audio.music&&!gain[0]&&channelFor(0)<0);
    else if(t-141<step){
     assert(audio.replay&&audio.track==route&&gain[0]>0&&channelFor(0)>0);
     expectReturnMusic(route?"romfs/again1.pcm":"romfs/again0.pcm");
     started=opens;
    }else assert(opens==started);
    if((t>=171&&t-171<step)||(t>=411&&t-411<step))
     assert(channelFor(50)==DIALOGUE_CH&&rate[DIALOGUE_CH]>=11025&&rate[DIALOGUE_CH]<=13230);
   }
   s.greeting=WELCOME_BACK;s.screen=ENTRY;s.view.epoch++;
   play_entrance_flow_begin(&s.entrance,0,s.origin+RESCUE_READY);
   heard(&s,s.origin+RESCUE_READY,139);
   assert(opens==started&&audio.replay&&channelFor(0)>0&&channelFor(139)>0);
   unsigned ambient=resets[INDICATOR_CH];
   s.screen=LOAD;s.view.major_round++;heard(&s,s.now+7,-1);
   assert(resets[INDICATOR_CH]==ambient+1&&channelFor(0)<0);
   assert(!audio.replay&&audio.track==route+1);
   expectReturnMusic(route?"romfs/room.pcm":"romfs/error.pcm");
  }else if(route==2){
   s.screen=HEAVEN;
   unsigned started=0;
   for(unsigned t=0;t<=HEAVEN_DOOR;t+=step){
    heard(&s,s.origin+t,-1);
    assert(channelFor(loss)<0&&channelFor(80)<0&&channelFor(48)<0);
    if(t<60)assert(!audio.music&&!gain[0]);
    else if(t-60<step){
     assert(!audio.replay&&audio.track==MUSIC_HEAVEN&&gain[0]>0&&!lowpass);
     expectReturnMusic("romfs/heaven.pcm");started=opens;
    }else assert(opens==started);
   }
   s.heavenPhase=1;s.origin+=HEAVEN_DOOR;heard(&s,s.origin,139);
   heard(&s,s.origin+HEAVEN_CHOICE,139);
   assert(opens==started&&audio.music&&channelFor(139)>0);
   s.heavenPhase=2;s.origin=s.now+1;heard(&s,s.origin,7);
   assert(!gain[0]&&!audio.music&&channelFor(7)>0);
   s.greeting=FINAL_RETURN;s.screen=ENTRY;s.view.epoch++;
   play_entrance_flow_begin(&s.entrance,0,s.origin+HEAVEN_DONE);
   heard(&s,s.origin+HEAVEN_DONE,-1);
   expectReturnMusic("romfs/again2.pcm");
   assert(audio.replay&&lowpass==436&&channelFor(7)<0);
  }else{
   s.screen=ENTRY;s.view.epoch++;s.mode=0;
   play_entrance_flow_begin(&s.entrance,0,s.origin);heard(&s,s.origin,-1);
   expectReturnMusic("romfs/techno.pcm");
   assert(!audio.replay&&channelFor(0)>0&&channelFor(80)<0&&channelFor(48)<0);
  }
 }
 puts("Terminal cut, rescue clicks and ambience, four alternate loops, heaven and endless return OK");
}
