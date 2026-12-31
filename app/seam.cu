// Estimate a luminance step at the input meridian. A separate pass avoids
// read-after-write races between neighboring rows. Leave true contours intact.
extern "C" __global__ void detect_step(unsigned char *pic,int w,int h,float *out){
 int y=blockIdx.x*blockDim.x+threadIdx.x;
 if(y>=h)return;
 float d[7];
 #pragma unroll
 for(int i=0;i<7;i++){
  unsigned char *p=pic+max(0,min(h-1,y+i-3))*w;
  float g=((int)p[3]-p[0]+p[w-1]-p[w-4])/6.f;
  d[i]=(int)p[0]-p[w-1]-g;
 }
 #pragma unroll
 for(int i=0;i<4;i++){
  for(int j=i+1;j<7;j++){
   float m=fminf(d[i],d[j]);d[j]=fmaxf(d[i],d[j]);d[i]=m;
  }
 }
 float v=d[3], e=(int)pic[y*w]-pic[y*w+w-1];
 float t=fabsf(v), m=fabsf(e), f=__saturatef(1-fabsf(e-v)*0.1f);
 float gain=__saturatef((28-m)*0.1f)*__saturatef((26-t)/9.f);
 out[y]=v*e>0?copysignf(gain*((1-f)*fminf(m,t)+f*m),e):0;
}
extern "C" __global__ void merge_step(unsigned char *pic,int w,int h,float *steps){
 int y=blockIdx.x*blockDim.y+threadIdx.y, x=threadIdx.x;
 if(y>=h)return;
 float fix=steps[y]*.25f*(1+cosf(3.14159265f*x/16.f));
 int i=y*w+x,j=y*w+w-1-x;
 pic[i]=__float2int_rn(fmaxf(0.f,fminf(255.f,pic[i]-fix)));
 pic[j]=__float2int_rn(fmaxf(0.f,fminf(255.f,pic[j]+fix)));
}
