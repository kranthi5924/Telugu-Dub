/* Windows x64 launcher for the bundled Python installer. */
typedef unsigned short W;
typedef unsigned int D;
typedef void *H;
#define WIN __attribute__((ms_abi))
extern WIN void ExitProcess(D) __attribute__((noreturn));
extern WIN D GetModuleFileNameW(H,W*,D);
extern WIN int CreateProcessW(W*,W*,H,H,int,D,H,W*,H,H);
extern WIN D WaitForSingleObject(H,D);
extern WIN int GetExitCodeProcess(H,D*);
extern WIN int CloseHandle(H);
extern WIN int MessageBoxW(H,const W*,const W*,D);
static W base[4096],exe[4200],args[8600];
static D si[26];
static struct {H process,thread; D id,tid;} pi;
static W *append(W *to,const W *from){while(*from)*to++=*from++;*to=0;return to;}
WIN void start(void){
 D n=GetModuleFileNameW(0,base,4096),code=1;
 if(n>0 && n<4096){
  while(n && base[n-1]!='\\')base[--n]=0;
  append(append(exe,base),L"MithiOffline\\python.exe");
  W *end=append(append(args,L"\""),exe);
  append(append(append(end,L"\" -B -X utf8 \""),base),L"install.py\" --wizard");
  si[0]=sizeof(si);
  if(CreateProcessW(exe,args,0,0,0,0,0,base,si,&pi)){
   CloseHandle(pi.thread);
   WaitForSingleObject(pi.process,0xffffffff);
   GetExitCodeProcess(pi.process,&code);
   CloseHandle(pi.process);
   if(code) MessageBoxW(0,L"Setup stopped. See QuickDub-Setup.log in the extracted folder. Extract the full ZIP to a short path and check the Windows x64 runtime.",L"QuickDub Setup",16);
   ExitProcess(code);
  }
 }
 MessageBoxW(0,L"Extract the complete ZIP before opening Setup.exe. Keep MithiOffline beside Setup.exe.",L"QuickDub Setup",16);
 ExitProcess(1);
}
