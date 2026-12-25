import hashlib,io,sys,json
from pathlib import Path
base=Path(__file__).resolve().parent
model=base.parent/'SvaraTTS'
import performance as acting
def tag(row):return acting.plan(row)[2]
def prompt(tok,row,refs):
 def human(s):return [128259,156939,*tok.encode(s,add_special_tokens=False),128260,128009]
 import re,unicodedata
 text=unicodedata.normalize('NFC',row['text'].strip())
 if not re.search('[అ-హ]',text):raise ValueError('Enter Telugu script first. Use Roman to Telugu in Subtitles.')
 if any(c.isalpha() and not '\u0c00'<=c<='\u0c7f' for c in text):
  raise ValueError('Mixed scripts in Svara dialogue. Write names and English words in Telugu using Pronunciation.')
 target=text+' <'+tag(row)+'>'
 mode=row.get('sv_mode','Clone')
 if mode in ('Telugu (Male)','Telugu (Female)'):
  style={'angry':'anger','fearful':'fear','disgusted':'disgust','surprised':'surprise'}.get(tag(row),tag(row))
  phrase=mode+': '+text+(' <'+style+'>' if style!='neutral' else '')
  return [128259,*tok.encode(phrase,add_special_tokens=True),128009,128260]
 if mode!='Clone' or not refs:raise ValueError('Select a valid Svara voice and provide audio for Clone.')
 transcript=(row.get('original') or '').strip()
 # Do not condition Telugu on subtitles in a different script.
 if not re.search('[అ-హ]',transcript) or any(c.isalpha() and not '\u0c00'<=c<='\u0c7f' for c in transcript):transcript=''
 return [128000]+(human(transcript) if transcript else [])+[128261,128257,*refs,128258,128262,128009]+human(target)+[128261,128257]
def pack(a,b,c):
 return [128266+j*4096+v for i,x in enumerate(a) for j,v in enumerate([x,b[2*i],*c[4*i:4*i+2],b[2*i+1],*c[4*i+2:4*i+4]])]
def unpack(ids):
 codes=[[],[],[]]
 for i,x in enumerate(ids[:len(ids)//7*7]):
  v=x-128266-4096*(i%7)
  if not 0<=v<4096:raise ValueError('Invalid Svara audio token')
  codes[[0,1,2,2,1,2,2][i%7]].append(v)
 return codes
def main():
 path=base/'snac24'/'pytorch_model.bin'
 if not path.exists():raise ValueError('Missing decoder. Save SNAC 24kHz pytorch_model.bin in '+str(path.parent))
 if hashlib.sha256(path.read_bytes()).hexdigest()!='4b8164cc6606bfa627f1a784734c1e539891518f1191ed9194fe1e3b9b4bff40':raise ValueError('Wrong or incomplete SNAC decoder')
 import torch,soundfile as sf,numpy as np
 from scipy.signal import resample_poly
 from snac import SNAC
 from transformers import AutoTokenizer,AutoModelForCausalLM
 row=json.loads(Path(sys.argv[1]).read_text('utf8'))
 torch.manual_seed(int(row.get('seed',42)))
 codec=SNAC.from_config(str(path.parent/'config.json'))
 codec.load_state_dict(torch.load(path,map_location='cpu',weights_only=True));codec.eval()
 with torch.inference_mode():
  refs=[]
  if row.get('sv_mode','Clone')=='Clone':
   x,r=sf.read(sys.argv[2],always_2d=True)
   if len(x)>r*7:row['original']=''
   x=resample_poly(x[:r*7].mean(1),24000,r).astype('float32')
   refs=pack(*(v[0].tolist() for v in codec.encode(torch.from_numpy(x)[None,None])))
  tok=AutoTokenizer.from_pretrained(model,local_files_only=True)
  ids=prompt(tok,row,refs)
  kwargs=dict(device_map='auto',dtype=torch.bfloat16,local_files_only=True)
  if torch.cuda.is_available():
   free=torch.cuda.mem_get_info()[0]//1048576
   if free<2700:raise ValueError('Svara needs more free GPU memory. Close other loaded voice models or select OmniVoice.')
   kwargs['max_memory']={0:str(free-920)+'MiB','cpu':'5GiB'}
  net=AutoModelForCausalLM.from_pretrained(model,**kwargs).eval()
  inp=torch.tensor([ids],device=net.device)
  preset=row.get('sv_mode','Clone')!='Clone'
  result=net.generate(inp,attention_mask=torch.ones_like(inp),use_cache=True,max_new_tokens=min(2800,int(180*max(2,row['end']-row['start'])+160)),do_sample=True,temperature=.65,top_p=.92,repetition_penalty=1.1,eos_token_id=128258 if preset else [128258,128009],pad_token_id=128263)[0,len(ids):].tolist()
  if preset and 128257 in result:result=result[len(result)-result[::-1].index(128257):]
  if not result or result[-1] not in (128258,128009):raise ValueError('Svara did not finish this line. Split the dialogue.')
  codes=unpack(result[:-1])
  if len(codes[0])<2:raise ValueError('No Svara audio. Try a clearer sample.')
  y=codec.decode([torch.tensor([c]) for c in codes]).flatten().numpy()
  sf.write(sys.argv[3],y,24000)
if __name__=='__main__':main()
