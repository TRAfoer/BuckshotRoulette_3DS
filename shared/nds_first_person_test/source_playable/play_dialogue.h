#ifndef PLAY_DIALOGUE_H
#define PLAY_DIALOGUE_H
#ifndef BR_LOCAL_TEXT_H
#include "../build/local_text.h"
#endif
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>

enum { PLAY_DIALOGUE_TEXT_BYTES=96,PLAY_DIALOGUE_TILE_BYTES=4096,
       PLAY_DIALOGUE_PAGE_BYTES=8192,PLAY_DIALOGUE_VRAM_BYTES=16384,
       PLAY_DIALOGUE_GLYPH_WIDTH=8,PLAY_DIALOGUE_GLYPH_HEIGHT=11,
       PLAY_DIALOGUE_ADVANCE=7,PLAY_DIALOGUE_LINE_HEIGHT=11 };
typedef enum { PLAY_DIALOGUE_NONE,PLAY_DIALOGUE_AMMO,PLAY_DIALOGUE_PHONE,
               PLAY_DIALOGUE_ITEMS,PLAY_DIALOGUE_INSPECTION,PLAY_DIALOGUE_CAREFUL,PLAY_DIALOGUE_WAIVER } PlayDialogueCue;
typedef struct {
    uint32_t epoch,ticket,cue,start,duration;
    char text[PLAY_DIALOGUE_TEXT_BYTES];
    bool active;
} PlayDialogue;
typedef struct {int left,top,width;unsigned height,lines,visible_chars;} PlayDialogueLayout;
static inline bool play_dialogue_font_load(const char *path,uint8_t font[95][11])
{
    FILE *f=fopen(path,"rb");if(!f)return false;uint32_t h[8];
    bool ok=fread(h,1,32,f)==32 && !memcmp(h,"DGF1",4) && h[1]==1 && h[2]==1077 &&
        h[3]==8 && h[4]==11 && h[5]==95 && h[6]==1045 && !h[7] &&
        fread(font,1,1045,f)==1045 && fgetc(f)==EOF && !ferror(f);
    if(fclose(f))ok=false;
    return ok;
}

static inline unsigned play_dialogue_length(const char *text)
{
    unsigned n=0;if(!text)return PLAY_DIALOGUE_TEXT_BYTES;
    while(n<PLAY_DIALOGUE_TEXT_BYTES && text[n])++n;
    return n;
}

/* The backdrop is measured from the complete sentence, never its typed prefix. */
static inline bool play_dialogue_layout(const char *text,unsigned visible,PlayDialogueLayout *layout)
{
    if(!text || !layout)return false;
    unsigned line=0,widest=0,lines=1,n=play_dialogue_length(text);
    if(!n || n>=PLAY_DIALOGUE_TEXT_BYTES)return false;
    for(unsigned i=0;i<n;++i){
        const unsigned c=(unsigned char)text[i];
        if(c=='\n'){
            if(++lines>2)return false;
            if(line>widest)widest=line;
            line=0;
        }else{
            if(c<32 || c>126 || ++line>30)return false;
        }
    }
    if(line>widest)widest=line;
    if(!widest)return false;
    const int width=(int)widest*PLAY_DIALOGUE_ADVANCE+9;
    const unsigned height=lines*PLAY_DIALOGUE_LINE_HEIGHT+4;
    *layout=(PlayDialogueLayout){(256-width)/2,180-(int)height,width,height,lines,visible<n?visible:n};
    return true;
}

static inline void play_dialogue_context(PlayDialogue *state,uint32_t epoch,uint32_t ticket)
{
    if(state && (state->epoch!=epoch || state->ticket!=ticket)){
        memset(state,0,sizeof(*state));state->epoch=epoch;state->ticket=ticket;
    }
}

static inline bool play_dialogue_offer(PlayDialogue *state,PlayDialogueCue cue,const char *text,
                                      uint32_t now,uint32_t duration)
{
    PlayDialogueLayout layout;
    if(!state || cue<=PLAY_DIALOGUE_NONE || cue>PLAY_DIALOGUE_WAIVER || !duration ||
       state->cue==(unsigned)cue || !play_dialogue_layout(text,0,&layout))return false;
    memset(state->text,0,sizeof(state->text));memcpy(state->text,text,strlen(text));
    state->cue=cue;state->start=now;state->duration=duration;state->active=true;
    return true;
}

static inline void play_dialogue_cancel(PlayDialogue *state)
{if(state)state->active=false;}

/* Original incrementDelay=.02 seconds, on the fixed60Hz presentation clock. */
static inline unsigned play_dialogue_typed(uint32_t elapsed,unsigned length)
{uint64_t count=1+(uint64_t)elapsed*5/6;return count<length?(unsigned)count:length;}
static inline unsigned play_dialogue_visible(const PlayDialogue *state,uint32_t now)
{
    if(!state || !state->active || now-state->start>=state->duration)return 0;
    return play_dialogue_typed(now-state->start,play_dialogue_length(state->text));
}

/* One pixel peak-to-peak, horizontal only; 30 changes/sec without gameplay RNG. */
static inline void play_dialogue_shake(uint32_t elapsed,int *x,int *y)
{
    *x=(int)((elapsed/2)&1u);*y=0;
}

static inline void play_dialogue_pixel(uint8_t *tiles,int x,int y,unsigned color)
{
    if((unsigned)x>=256 || (unsigned)y>=32)return;
    const unsigned at=(unsigned)x/64*1024+((unsigned)y/8*8+(unsigned)x%64/8)*32+
                      (unsigned)y%8*4+(unsigned)x%8/2;
    const unsigned shift=((unsigned)x&1u)*4;
    tiles[at]=(uint8_t)((tiles[at]&~(15u<<shift))|((color&15u)<<shift));
}

/* Four64x32 sprites in 1D32-byte mapping; zero is transparent,1 black,2 white. */
static inline void play_dialogue_render(uint8_t tiles[PLAY_DIALOGUE_TILE_BYTES],const uint8_t font[95][11],
                                       const char *text,unsigned visible,bool backdrop)
{
    PlayDialogueLayout layout;memset(tiles,0,PLAY_DIALOGUE_TILE_BYTES);
    if(!font || !play_dialogue_layout(text,visible,&layout))return;
    if(backdrop){
        for(unsigned y=0;y<layout.height;++y)for(int x=layout.left;x<layout.left+layout.width;++x)
            play_dialogue_pixel(tiles,x,(int)y,1);
        return;
    }
    unsigned begin=0,row=0,index=0;
    while(text[begin]){
        unsigned end=begin;while(text[end] && text[end]!='\n')++end;
        const int left=(256-((int)(end-begin)*PLAY_DIALOGUE_ADVANCE+1))/2;
        for(unsigned i=begin;i<end;++i,++index){
            if(index>=layout.visible_chars)break;
            const unsigned letter=(unsigned char)text[i];
            for(unsigned y=0;y<PLAY_DIALOGUE_GLYPH_HEIGHT;++y)for(unsigned x=0;x<PLAY_DIALOGUE_GLYPH_WIDTH;++x){
                if(font[letter-32][y]&(1u<<x))
                    play_dialogue_pixel(tiles,left+(int)(i-begin)*PLAY_DIALOGUE_ADVANCE+(int)x,2+(int)row*PLAY_DIALOGUE_LINE_HEIGHT+(int)y,2);
            }
        }
        if(!text[end] || index>=layout.visible_chars)break;
        begin=end+1;++row;++index; /* A source newline also occupies one typing tick. */
    }
}

static inline bool play_dialogue_ammo(char *out,size_t size,unsigned live,unsigned blank)
{
    if(!out || !size || live+blank<1 || live+blank>8)return false;
    int count=snprintf(out,size,BR_EN_AMMO_FMT,live,live==1?".":"S.",blank,blank==1?".":"S.");
    if(count<0 || (size_t)count>=size){out[0]=0;return false;}return true;
}

/* Original zero-based load index, fixed when the committed phone result is made. */
static inline bool play_dialogue_phone(char *out,size_t size,int shell_index,unsigned shell)
{
    static const char *const order[]={"FIRST","SECOND","THIRD","FOURTH","FIFTH","SIXTH","SEVENTH","EIGHTH"};
    if(!out || !size)return false;
    int count=shell_index<0 || shell_index>7 || shell>1?snprintf(out,size,BR_EN_UNFORTUNATE):
        snprintf(out,size,BR_EN_PHONE_FMT,order[shell_index],shell?BR_EN_LIVE:BR_EN_BLANK);
    if(count<0 || (size_t)count>=size){out[0]=0;return false;}return true;
}

static inline const char *play_item_description(unsigned item)
{
    static const char *const descriptions[]={NULL,"Ejects the current shell.","Restore 1 charge.",
        "Inspect the current shell.","Double damage for the next shot.","Skip your opponent's next turn.",
        "50%: gain 2 or lose 1 charge.","Invert the current shell.","Reveal a later shell.","Use an opponent's item."};
    return item>0 && item<sizeof(descriptions)/sizeof(*descriptions)?descriptions[item]:NULL;
}
#endif
