/* Host computational witness, input: timestamp_us mask E0..E6 rows. */
#include "phase_field.h"
#include <math.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#define RATE 24000
typedef struct {uint64_t t;unsigned mask;float values[SC_PHASE_N];} row;
static int u16(FILE *f,unsigned x){return fputc(x&255,f)!=EOF&&fputc((x>>8)&255,f)!=EOF;}
static int u32(FILE *f,uint32_t x){return u16(f,x&65535)&&u16(f,x>>16);}
static int tag(FILE *f,const char *s){return fwrite(s,1,4,f)==4;}
static int header(FILE *f,uint32_t n){return tag(f,"RIFF")&&u32(f,36+4*n)&&tag(f,"WAVE")&&tag(f,"fmt ")&&u32(f,16)&&u16(f,1)&&u16(f,2)&&u32(f,RATE)&&u32(f,RATE*4)&&u16(f,4)&&u16(f,16)&&tag(f,"data")&&u32(f,4*n);}
static int pcm(FILE *f,float x){return isfinite(x)&&fabsf(x)<=.32f&&u16(f,(uint16_t)(int16_t)lrintf(x*32767));}
static uint32_t sample_at(uint64_t t){return (uint32_t)((t*RATE+500000)/1000000);}
int main(int argc,char **argv){
  if(argc!=3)return 2;
  FILE *in=fopen(argv[1],"r");if(!in)return 3;
  row frames[720];unsigned n=0;int scanned;
  for(;;){
    row q;scanned=fscanf(in,"%" SCNu64 " %u %f %f %f %f %f %f %f",&q.t,&q.mask,&q.values[0],&q.values[1],&q.values[2],&q.values[3],&q.values[4],&q.values[5],&q.values[6]);
    if(scanned==EOF)break;
    if(scanned!=9||n>=720||q.t>12000000||q.mask>127||(n&&q.t<=frames[n-1].t)){fclose(in);return 4;}
    frames[n++]=q;
  }
  fclose(in);if(n<2||frames[0].t!=0)return 4;
  sc_phase synth;if(!sc_phase_init(&synth,RATE,.5f))return 5;
  FILE *out=fopen(argv[2],"wb");if(!out)return 6;
  uint32_t samples=sample_at(frames[n-1].t)+RATE*55/100;unsigned i=0;int ok=header(out,samples);
  for(uint32_t p=0;ok&&p<samples;p++){
    while(i<n&&sample_at(frames[i].t)<=p){(void)sc_phase_control(&synth,frames[i].values,(uint8_t)frames[i].mask,frames[i].t);i++;}
    float l,r;sc_phase_sample(&synth,&l,&r);ok=pcm(out,l)&&pcm(out,r);
  }
  if(fclose(out)!=0)ok=0;
  printf("native phase state: %zu bytes; samples: %" PRIu32 "; physical NOT RUN\n",sizeof(synth),samples);
  return ok?0:7;
}
