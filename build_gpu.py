from pathlib import Path
import os, ctypes as C
src=Path(__file__).resolve().parent
app=src/"build"/"Panorama360"/"app"
def gpu():
 cuda=Path(os.environ['CUDA_PATH'])/'bin'
 if (cuda/'x64').exists():cuda/='x64'
 with os.add_dll_directory(str(cuda)):
  rt=C.WinDLL(str(next(cuda.glob('nvrtc64_*.dll'))))
  pr=C.c_void_p()
  assert rt.nvrtcCreateProgram(C.byref(pr),(src/'app'/'sphere.cu').read_bytes()+b'\n'+(src/'app'/'seam.cu').read_bytes(),b'sphere.cu',0,None,None)==0
  opt=(C.c_char_p*2)(b'--gpu-architecture=compute_75',b'--use_fast_math')
  code=rt.nvrtcCompileProgram(pr,2,opt)
  n=C.c_size_t()
  if code:
   rt.nvrtcGetProgramLogSize(pr,C.byref(n));log=C.create_string_buffer(n.value);rt.nvrtcGetProgramLog(pr,log);raise RuntimeError(log.value)
  assert rt.nvrtcGetPTXSize(pr,C.byref(n))==0
  buf=C.create_string_buffer(n.value);assert rt.nvrtcGetPTX(pr,buf)==0;rt.nvrtcDestroyProgram(C.byref(pr))
  (app/'sphere.ptx').write_bytes(buf.value)
  count=C.c_int()
  assert not rt.nvrtcGetNumSupportedArchs(C.byref(count))
  arch=(C.c_int*count.value)()
  assert not rt.nvrtcGetSupportedArchs(arch)
  for sm in sorted(set(arch)):
   if sm<75:continue
   pr=C.c_void_p()
   assert not rt.nvrtcCreateProgram(C.byref(pr),(src/'app'/'sphere.cu').read_bytes()+b'\n'+(src/'app'/'seam.cu').read_bytes(),b'sphere.cu',0,None,None)
   opt[0]=('--gpu-architecture=sm_%d'%sm).encode()
   assert not rt.nvrtcCompileProgram(pr,2,opt),sm
   assert not rt.nvrtcGetCUBINSize(pr,C.byref(n))
   buf=C.create_string_buffer(n.value)
   assert not rt.nvrtcGetCUBIN(pr,buf)
   (app/('sphere%d.cubin'%sm)).write_bytes(buf.raw)
   rt.nvrtcDestroyProgram(C.byref(pr))
   print('CUDA',sm)
 print('GPU ready')
