import ctypes as c,re
from pathlib import Path
lib=c.CDLL("libLLVM-19.so")
P,S,I=c.c_void_p,c.c_char_p,c.c_int
def fn(name,res,*args):
 f=getattr(lib,'LLVM'+name);f.argtypes=args;f.restype=res;return f
for name in ['X86TargetInfo','X86Target','X86TargetMC','X86AsmParser','X86AsmPrinter']:fn('Initialize'+name,None)()
triple=b'x86_64-pc-windows-msvc'
target=P();msg=S()
assert not fn('GetTargetFromTriple',I,S,P,P)(triple,c.byref(target),c.byref(msg))
mach=fn('CreateTargetMachine',P,P,S,S,S,I,I,I)(target,triple,b'generic',b'',2,0,0)
mod=fn('ModuleCreateWithName',P,S)(b'setup')
fn('SetTarget',None,P,S)(mod,triple)
s=Path('launch.s').read_text()
s=re.sub(r'^\s*\.(type|size|local|file|section\s+\.note).*$', '',s,flags=re.M)
s=re.sub(r'\.section\s+\.rodata.*','.section .rdata,"dr"',s)
s=re.sub(r'\.comm\s+(\w+),(\d+),\d+',r'.bss\n.balign 16\n\1: .zero \2',s)
fn('SetModuleInlineAsm2',None,P,S,c.c_size_t)(mod,s.encode(),len(s.encode()))
if fn('TargetMachineEmitToFile',I,P,P,S,I,P)(mach,mod,b'launcher.obj',1,c.byref(msg)):raise Exception(msg.value)
