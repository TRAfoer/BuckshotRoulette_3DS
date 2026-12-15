#pragma once
static int eyeSign;
typedef struct {unsigned calls,triangles;} Stats;
static Stats stats[3];
static inline void countPrimitive(int type,unsigned count){
 Stats *s=stats+(eyeSign>0?2:eyeSign<0?1:0);
 s->calls++;s->triangles+=type==GPU_TRIANGLES?count/3:count-2;
}
static void measuredElements(GPU_Primitive_t primitive,int count,int type,const void *indices){
 countPrimitive(primitive,count);
 C3D_DrawElements(primitive,count,type,indices);
}
static void measuredArrays(GPU_Primitive_t primitive,int first,int count){
 countPrimitive(primitive,count);
 C3D_DrawArrays(primitive,first,count);
}
#define C3D_DrawElements measuredElements
#define C3D_DrawArrays measuredArrays
