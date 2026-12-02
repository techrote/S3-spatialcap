#include "phase_field.h"
#include <math.h>
#include <string.h>
#define TAU 6.2831853071795864769f
static float clip(float v,float lo,float hi){return fmaxf(lo,fminf(hi,v));}
static const int scale[SC_PHASE_N]={0,3,5,7,10,12,15};
static const float pan[SC_PHASE_N]={0,.52f,.26f,-.26f,-.52f,-.26f,.26f};
int sc_phase_init(sc_phase *s,float fs,float shape){
  if(!s||!isfinite(fs)||fs<8000||fs>192000||!isfinite(shape)||shape<0||shape>1)return 0;
  memset(s,0,sizeof(*s));s->fs=fs;s->shape=shape;s->alpha=-expm1f(-1/(fs*.018f));
  for(size_t i=0;i<SC_PHASE_N;i++)s->frequency[i]=130.8128f*powf(2,scale[i]/12.f);
  return 1;
}
void sc_phase_panic(sc_phase *s){
  const float fs=s->fs,shape=s->shape;
  (void)sc_phase_init(s,fs,shape);
}
int sc_phase_control(sc_phase *s,const float v[SC_PHASE_N],uint8_t valid,uint64_t t){
  if(!v||valid>127||(s->have_time&&(t<=s->timestamp_us||t-s->timestamp_us>250000))){sc_phase_panic(s);return 0;}
  float raw[SC_PHASE_N],sum=0;unsigned count=0;
  for(size_t i=0;i<SC_PHASE_N;i++){if(valid&(1u<<i)){if(!isfinite(v[i])||v[i]<0){sc_phase_panic(s);return 0;}raw[i]=clip(v[i],0,2);count++;}else raw[i]=0;sum+=raw[i];}
  if(count<4){sc_phase_panic(s);return 0;}
  const int active=sum>.035f;
  const int continuous=active&&s->have_time&&s->previous_active&&s->valid==valid;
  const float dt=continuous?(float)(t-s->timestamp_us)*.000001f:1;
  s->motion=0;s->level=active?-expm1f(-sum*1.3f):0;
  for(size_t i=0;i<SC_PHASE_N;i++){const float p=active?raw[i]/sum:0;
    if(continuous)s->motion+=fabsf(clip((p-s->previous_p[i])/dt,-8,8))/8;
    s->previous_p[i]=p;s->target[i]=p*s->level;}
  s->motion=clip(s->motion,0,1);s->valid=valid;s->previous_active=(uint8_t)active;s->timestamp_us=t;s->since=0;s->live=s->have_time=1;return 1;
}
void sc_phase_sample(sc_phase *s,float *left,float *right){
  *left=*right=0;
  if(!s->live)return;
  if(++s->since>(uint32_t)(s->fs*.25f)){sc_phase_panic(s);return;}
  for(size_t i=0;i<SC_PHASE_N;i++)s->w[i]+=s->alpha*(s->target[i]-s->w[i]);
  float next[SC_PHASE_N],l=0,r=0;
  for(size_t i=0;i<SC_PHASE_N;i++){
    const size_t j=(i+1)%SC_PHASE_N;const float p=s->phase[i],neighbor=s->w[j],w=s->w[i];
    const float k=(10+50*s->shape)*neighbor+10*s->motion;
    next[i]=p+TAU*(s->frequency[i]+k*sinf(s->phase[j]-p))/s->fs;
    if(next[i]>=TAU)next[i]-=TAU;
    const float v=w*(sinf(p+2.1f*neighbor*sinf(s->phase[j]))+.22f*sinf(2*p));
    l+=v*(1-pan[i])*.5f;r+=v*(1+pan[i])*.5f;
  }
  memcpy(s->phase,next,sizeof(next));*left=.32f*tanhf(l);*right=.32f*tanhf(r);
}
