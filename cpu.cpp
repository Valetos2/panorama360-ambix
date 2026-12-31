// Run the exact same spatial transform and guarded seam kernels on the CPU.
#include <algorithm>
#include <cmath>
#include <vector>
#include <thread>
#include <cstdint>
using std::min;using std::max;using std::thread;using std::vector;
#pragma warning(disable:4068)
struct Dim { int x,y; };
struct float4 {float x,y,z,w;};
static thread_local Dim blockIdx{},threadIdx{},blockDim{1,1};
#define __device__
#define __forceinline__ __forceinline
#define __global__ inline
inline float __saturatef(float x){return min(1.0f,max(0.0f,x));}
inline int __float2int_rd(float x){return (int)floorf(x);}
inline int __float2int_rn(float x){return (int)nearbyintf(x);}
inline void __sincosf(float x,float *s,float *c){*s=sinf(x);*c=cosf(x);}
inline float4 make_float4(float x,float y,float z,float w){return {x,y,z,w};}
#include "app/seam.cu"
#include "app/sphere.cu"
extern "C" __declspec(dllexport) int process_frame(unsigned char *pic,unsigned char *dst,int w,int h,float pan,float tilt,int repair){
 if(!pic||!dst||w<32||h<16||w%2||h%2)return 1;
 if(repair){
    std::vector<float> vals(h);
    for(int y=0;y<h;y++){blockIdx={y,0};threadIdx={0,0};detect_step(pic,w,h,vals.data());}
    for(int y=0;y<h;y++){blockIdx={y,0};for(int x=0;x<16;x++){threadIdx={x,0};merge_step(pic,w,h,vals.data());}}
 }
 float st=sinf(tilt),ct=cosf(tilt);
 int m=min(10,max(1,(int)thread::hardware_concurrency()/2));
 vector<thread> threads;
 for(int k=0;k<m;k++)threads.emplace_back([=]{
  for(int y=k;y<h*3/2;y+=m){
   if(pan==0 && tilt==0){
    int q=y*w,scale=y<h?219:224;
    for(int x=q;x<q+w;x++)dst[x]=16+(pic[x]*scale+127)/255;
   }else{
    blockIdx={0,y};
    for(int x=0;x<w;x++){
     threadIdx={x,0};rotate_sphere(pic,dst,w,w,h,pan,st,ct);
    }
   }
  }
 });
 for(auto &t:threads)t.join();
 return 0;
}
