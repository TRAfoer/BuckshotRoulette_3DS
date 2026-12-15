#pragma once
#include "type.h"
#include "lang_fonts.h"

typedef struct {int w,h; const unsigned *rows;} TextGlyph;
static inline const unsigned *glyph(int face,char c){
 int i=(c>=32&&c<=126)?c-32:0;
 return face==0?glyph0[i]:face==1?glyph1[i]:face==2?glyph2[i]:face==3?glyph3[i]:face==4?glyph4[i]:face==5?glyph5[i]:glyph6[i];
}
static inline TextGlyph nextGlyph(int face,const char **text){
 static const int heights[]={12,15,19,28,13,11,15};
 const unsigned char *p=(const unsigned char*)*text;
 unsigned c=*p++;
 if(c<128){
  *text=(const char*)p;
  const unsigned *v=glyph(face,(char)c);
  return (TextGlyph){(int)v[0],heights[face],v+1};
 }
 unsigned n=c>=0xf0?3:c>=0xe0?2:1;
 c&=0x3fu>>n;
 while(n--&&(*p&0xc0)==0x80)c=(c<<6)|(*p++&63u);
 *text=(const char*)p;
 unsigned lo=0,hi=sizeof languageCodes/sizeof *languageCodes;
 while(lo<hi){
  unsigned m=(lo+hi)>>1;
  if(languageCodes[m]<c)lo=m+1;
  else hi=m;
 }
 if(lo>=sizeof languageCodes/sizeof *languageCodes||languageCodes[lo]!=c){
  const unsigned *v=glyph(face,'?');
  return (TextGlyph){(int)v[0],heights[face],v+1};
 }
 const unsigned *v=face==3?unicode28[lo]:face==2?unicode19[lo]:face==1||face==6?unicode15[lo]:
                   face==5?unicode11[lo]:unicode12[lo];
 return (TextGlyph){(int)v[0],face==4?12:heights[face],v+1};
}
static inline int span(int face,const char *s){
 int w=0;
 while(*s&&*s!='\n')w+=nextGlyph(face,&s).w;
 return w;
}
