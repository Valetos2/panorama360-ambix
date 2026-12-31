// Rotate the viewing sphere itself so the centre follows the Studio camera.
// Source is full-range NV12. Sample luma and left-sited chroma separately.
__device__ __forceinline__ float4 weights(float t) {
    float a = t*(1.0f-t)*0.5f;
    return make_float4(-a*(1-t), 1-t+a*(2-3*t), t+a*(3*t-1), -a*t);
}
__device__ __forceinline__ int wrap(int x,int w) {
    return x < 0 ? x+w : (x>=w ? x-w : x);
}
__device__ __forceinline__ float mix4(float a,float b,float c,float d,float4 w) {
    return a*w.x+b*w.y+c*w.z+d*w.w;
}
template<int step>
__device__ __forceinline__ unsigned char sample(const unsigned char *src,int pitch,int w,int h,
                                                 float x,float y) {
    int ix=__float2int_rd(x), iy=__float2int_rd(y);
    float4 wx=weights(x-(float)ix), wy=weights(y-(float)iy);
    float rows[4];
    #pragma unroll
    for(int j=0;j<4;j++) {
        int v=iy+j-1, u=ix;
        if(v<0){v=-v-1;u+=w/2;}
        else if(v>=h){v=2*h-1-v;u+=w/2;}
        const unsigned char *p=src+v*pitch;
        rows[j]=mix4(p[wrap(u-1,w)*step],p[wrap(u,w)*step],p[wrap(u+1,w)*step],p[wrap(u+2,w)*step],wx);
    }
    float value=mix4(rows[0],rows[1],rows[2],rows[3],wy);
    return (unsigned char)__float2int_rn(16.f+(step==1?219.f:224.f)*__saturatef(value*(1.f/255.f)));
}
extern "C" __global__ void rotate_sphere(const unsigned char *src, unsigned char *out, int pitch, int w,int h,
                                         float pan,float st,float ct) {
    int x=blockIdx.x*blockDim.x+threadIdx.x, y=blockIdx.y*blockDim.y+threadIdx.y;
    if(x>=w || y>=3*h/2) return;
    bool uv=y>=h;
    int width=uv?w/2:w, height=uv?h/2:h, u=uv?x/2:x, v=uv?y-h:y;
    float dx=uv?0.25f:0.5f;
    constexpr float pi=3.14159265358979323846f;
    float scale=height/pi, sl,cl,sp,cp;
    __sincosf((u+dx-width*.5f)/scale,&sl,&cl);
    __sincosf((height*.5f-v-.5f)/scale,&sp,&cp);
    float forward=ct*cp*cl-st*sp, side=cp*sl, up=st*cp*cl+ct*sp;
    float sx=(atan2f(side,forward)-pan)*scale+width*.5f-dx;
    sx-=floorf(sx/width)*width;
    float sy=height*.5f-atan2f(up,sqrtf(forward*forward+side*side))*scale-.5f;
    out[y*w+x]=uv ? sample<2>(src+h*pitch+(x&1),pitch,width,height,sx,sy)
                  : sample<1>(src,pitch,width,height,sx,sy);
}
