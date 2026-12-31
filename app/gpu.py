from common import *
import ctypes as C

def check(code):
    if code!=0: raise RuntimeError('GPU error '+str(code))
P=C.c_void_p
I=C.c_int
F=C.c_float
class Warp:
    def __init__(self):

        self.lib=C.WinDLL('nvcuda.dll')
        lib=self.lib
        check(lib.cuInit(0))
        self.ctx=P()
        check(lib.cuDevicePrimaryCtxRetain(C.byref(self.ctx),0))
        check(lib.cuCtxSetCurrent(self.ctx))
        major,minor=I(),I()
        check(lib.cuDeviceGetAttribute(C.byref(major),75,0))
        check(lib.cuDeviceGetAttribute(C.byref(minor),76,0))
        obj=here/('sphere%d.cubin'%(major.value*10+minor.value))
        if not obj.exists():obj=here/'sphere.ptx'
        print('CUDA',obj.name,flush=True)
        buf=C.create_string_buffer(obj.read_bytes())
        self.mod,self.fn=P(),P()
        check(lib.cuModuleLoadData(C.byref(self.mod),buf))
        check(lib.cuModuleGetFunction(C.byref(self.fn),self.mod,b'rotate_sphere'))
        self.det,self.merge,self.steps=P(),P(),P()
        check(lib.cuModuleGetFunction(C.byref(self.det),self.mod,b'detect_step'))
        check(lib.cuModuleGetFunction(C.byref(self.merge),self.mod,b'merge_step'))
        check(lib.cuMemAlloc_v2(C.byref(self.steps),C.c_size_t(h*4)))
        self.tmp=P()
        check(lib.cuMemAlloc_v2(C.byref(self.tmp),C.c_size_t(w*h*3//2)))
    def run(self,frame,pan,tilt,repair=True):
        inp=P(frame.GetPtrToPlane(0))
        assert frame.GetPtrToPlane(1)==inp.value+w*h and frame.strides[0]==w
        args=[inp,self.tmp,I(w),I(w),I(h),F(pan),F(math.sin(tilt)),F(math.cos(tilt))]
        argptr=(P*len(args))(*(C.addressof(x) for x in args))
        check(self.lib.cuCtxSetCurrent(self.ctx))
        if repair:
            m=[inp,I(w),I(h),self.steps]
            p=(P*4)(*(C.addressof(x) for x in m))
            check(self.lib.cuLaunchKernel(self.det,(h+127)//128,1,1,128,1,1,0,None,p,None))
            check(self.lib.cuLaunchKernel(self.merge,(h+7)//8,1,1,16,8,1,0,None,p,None))
        check(self.lib.cuLaunchKernel(self.fn,(w+31)//32,(h*3//2+7)//8,1,32,8,1,0,None,argptr,None))
        check(self.lib.cuMemcpyDtoD_v2(inp,self.tmp,C.c_size_t(w*h*3//2)))
        check(self.lib.cuStreamSynchronize(None))
