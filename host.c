#include "walk.h"
__declspec(dllexport) int selectDraws(Map *m,Draw *d,Camera *c,int doors,int use,uint32_t *list){return visible(m,d,*c,doors,use,list);}
__declspec(dllexport) void coords(Camera *c,Basis *b){*b=axes(*c);}
__declspec(dllexport) void moveEye(Camera *c,int doors,float f,float s,float y,float p,float dt){walk(c,doors,f,s,y,p,dt);}
__declspec(dllexport) int doorToggle(Camera *c,int doors){return toggleDoor(*c,doors);}
__declspec(dllexport) void mixRgb(float t,int scheme,int f,float flash,int sector,uint8_t *o){tint(t,scheme,f,flash,sector,o);}

