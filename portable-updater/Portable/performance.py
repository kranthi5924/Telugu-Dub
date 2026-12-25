"""Offline synthesis directions and conservative original-performance suggestions.

Svara's existing six expressive tags are retained. Suggestions are not emotion
recognition probabilities: audio features describe delivery, not inner feelings.
No subtitle, reference transcript, timing, voice bank or take is edited here.
"""
import math
import re
import secrets
import unicodedata

VERSION = 'svara-te-1'
groups = {
    'angry': 'Angry Shouting Furious Urgent Rage Aggressive Yelling',
    'sad': 'Sad Crying Heartbroken Sorrow Grief',
    'fearful': 'Worried Fearful Terrified Scared Nervous Afraid Fear',
    'happy': 'Happy Joyful Laughing Excited Joy',
    'disgusted': 'Disgusted Disgust',
    'surprised': 'Surprised Shocked Confused Surprise'
}
tags = {key.lower(): tag for tag, names in groups.items() for key in names.split()}

def intensity(value, default=65):
    try:
        return max(0, min(100, int(float(value))))
    except (ValueError, TypeError, OverflowError):
        return default

def plan(row):
    name = str(row.get('emotion') or 'Natural').strip().lower()
    k = intensity(row.get('strength', 65))
    if not k or name in ('normal', 'natural', 'neutral'):
        return 'natural', 0, 'neutral'
    tag = tags.get(name, 'neutral')
    if name in ('commanding', 'determined') and k >= (65 if name == 'commanding' else 85):
        tag = 'angry'
    if name in ('mocking', 'sarcastic') and k >= 65:
        tag = 'disgusted'
    if name == 'hesitant' and k >= 65:
        tag = 'fearful'
    return name, k, tag

def override(row):
    text=str(row.get('text') or '').strip()
    return str(row.get('spoken_text') or '').strip() if row.get('spoken_for',text)==text else ''

def spoken(row):
    """Use an explicit pronunciation override, never rewrite the saved subtitle."""
    value = override(row) or str(row.get('text') or '').strip()
    return unicodedata.normalize('NFC', value)

def wording(row):
    name,k,_ = plan(row)
    t = spoken(row)
    if not t or k < 35:
        return t
    # Explicit spelling and pauses are the user's direction; do not rewrite them.
    if override(row):
        return t
    # Only change punctuation, not words, interrogatives, or numerical notation.
    if name in ('angry','commanding','shouting','urgent','furious','excited','joyful','determined','yelling','rage'):
        if k >= 80:
            t = re.sub(r'(?<!\d)[,，](?=\s)', '!', t, count=1)
        if k >= 60 and not t.endswith(('?','!','…','...')):
            t = t.rstrip('.।')+'!'
    elif name in ('mocking','sarcastic','hesitant','heartbroken','crying','worried','sad','tender','whisper','calm','fearful','terrified','confused'):
        if k >= 55:
            # Keep existing clause boundaries rather than adding a pause inside a phrase.
            t = re.sub(r'(?<!\d)[,，](?=\s)', '…', t, count=1)
        if name in ('whisper','calm','tender','sad','heartbroken','crying','hesitant') and not t.endswith(('?','…','...')):
            t = t.rstrip('.!।')+('…' if k>=65 and name!='calm' else '.')
    return t

def prepare(row):
    out = dict(row, text=spoken(row) if row.get('sv_mode','Clone')!='Clone' else wording(row))
    if row.get('takes') or row.get('_retake'):
        out['seed'] = secrets.randbelow(2147483600)+43
    return out

def hint(engine, feel, strength):
    name,k,tag = plan(dict(emotion=feel, strength=strength))
    if engine.startswith('Mithi'):return 'Mithi  |  '+name.title()+'  /  pitch and pauses'
    if engine.startswith('Svara'):
        if tag != 'neutral':
            return 'Svara  |  '+name.title()
        return 'Svara  |  Neutral'
    return 'OmniVoice  |  '+('natural' if not k else 'phrasing / mix')

def features(samples, rate):
    """Estimate level, pitch movement and pauses; reject weak/noisy input.

    Numpy/scipy already ship with QuickDub. Use an 8 kHz analysis stream only;
    never resample or modify the actual recording.
    """
    import numpy as np
    from scipy.signal import resample_poly, butter, sosfilt
    x = np.asarray(samples, dtype=np.float32)
    if x.ndim == 2:
        x = x.mean(axis=1)
    if x.ndim != 1 or rate <= 0 or len(x) < rate*.32 or not np.isfinite(x).all():
        return None
    div = math.gcd(int(rate), 8000)
    x = resample_poly(x, 8000//div, int(rate)//div)
    x = sosfilt(butter(2, 70, 'highpass', fs=8000, output='sos'), x)
    n, hop = 320, 160
    frames = np.lib.stride_tricks.sliding_window_view(x, n)[::hop]
    levels = 20*np.log10(np.sqrt(np.mean(frames**2, axis=1))+1e-8)
    peak = float(np.percentile(levels, 85))
    if peak < -46:
        return None
    gate = max(-48, peak-26)
    active = levels >= gate
    if active.sum() < 9:
        return None
    where = np.flatnonzero(active)
    lo,hi = int(where[0]),int(where[-1])+1
    pauses = np.diff(np.r_[True, active[lo:hi], True].astype('int8'))
    pause_frames = [b-a for a,b in zip(np.flatnonzero(pauses==-1), np.flatnonzero(pauses==1)) if b-a>=6]
    # Normalized autocorrelation for voiced frames. Low periodicity is not a
    # pitch value; unvoiced consonants/music/noise should not inflate contours.
    pitches = []
    for frame,on in zip(frames[::2],active[::2]):
        if not on:
            continue
        v = frame-frame.mean()
        ac = np.correlate(v,v,'full')[n-1:]
        if ac[0] <= 1e-10:
            continue
        ac /= ac[0]
        low, high = 17, 116   # ~70–470 Hz
        peaks = np.flatnonzero((ac[low:high]>ac[low-1:high-1]) & (ac[low:high]>=ac[low+1:high+1]))+low
        if not len(peaks):
            continue
        best = ac[peaks].max()
        if best < .55:
            continue
        lag = int(peaks[ac[peaks] >= max(.55,.9*best)][0])
        pitches.append(8000/lag)
    voiced = len(pitches)/max(1,int(active[::2].sum()))
    if len(pitches) < 5 or voiced < .25:
        return None
    semis = 12*np.log2(np.asarray(pitches)/100.)
    return dict(level=float(np.percentile(levels[active],70)),
                pitch=float(np.median(semis)),
                spread=float(np.percentile(semis,90)-np.percentile(semis,10)),
                rise=float(np.median(semis[-max(2,len(semis)//4):])-np.median(semis[:max(2,len(semis)//4)])),
                pause=float(sum(pause_frames)/max(1,hi-lo)),
                voiced=float(voiced), elapsed=float(len(x)/8000))

def analyse_line(path,row):
    import soundfile as sf
    a,b=float(row['start']),float(row['end'])
    if not (math.isfinite(a) and math.isfinite(b) and 0<=a<b and b-a>=.32):
        return None
    with sf.SoundFile(path) as f:
        begin=min(len(f), round(a*f.samplerate))
        end=min(len(f), round(min(b,a+30)*f.samplerate))
        if end<=begin:
            return None
        f.seek(begin)
        return features(f.read(end-begin,dtype='float32',always_2d=True), f.samplerate)

def baseline(items):
    import statistics
    if len(items)<3:
        return None
    return {key:statistics.median(x[key] for x in items) for key in ('level','pitch','spread')}

def suggestion(f, base=None, source=''):
    """Return an acting cue, strength, mix contour amount, short rationale."""
    if not f:
        return None
    delta = f['level']-base['level'] if base else None
    elevated = delta is not None and delta>=5
    quiet = delta is not None and delta<=-6
    wide = f['spread'] >= 6 and (not base or f['spread']>=base['spread']+1.5)
    raised = base is not None and f['pitch']-base['pitch']>=3
    question = str(source).rstrip().endswith('?')
    if elevated and wide:
        return ('Urgent', 80, 45, 'Louder, wider pitch movement')
    if elevated and raised:
        return ('Commanding', 65, 40, 'Louder and higher than speaker baseline')
    if wide and f['rise']>=3 and not question:
        return ('Surprised', 65, 35, 'Wide rising pitch; review context')
    if quiet and f['spread']<=3.5:
        return ('Tender', 55, 30, 'Quieter, narrow pitch movement')
    if f['spread']<=1.5 and f['pause']<.2:
        return ('Calm', 45, 25, 'Steady pitch; review context')
    # Normal speaking, questions, and ambiguous lines should remain unforced.
    return None

def recommend(path,row,profiles,legacy=None,feat=None,base=None):
    """Keep the existing detector; supplement neutral/unknown results by audio.
    `feat=False` explicitly indicates that audio was checked but was unclear.
    """
    if feat is None:
        feat=analyse_line(path,row)
    if not feat:
        return None
    # Respect existing classifier's recognized labels when usable. Its score
    # is not documented by this delivery, so don't display it as confidence.
    if legacy is not None:
        try:
            result=legacy(path,row)
            name=result[0]
        except Exception:
            name=None
        if name in profiles and plan(dict(emotion=name,strength=75))[2]!='neutral':
            return (name,75,35,'Existing detector; review original')
    proposed=suggestion(feat,base,row.get('source_text') or row.get('source') or '')
    return proposed if proposed and proposed[0] in profiles else None

def scan(path,rows,ids,profiles,legacy=None,progress=None,guard=None):
    """Analyse selected rows and related speaker lines for relative baselines.
    Return results only; committing them is a separate user action.
    """
    targets=set(ids)
    speakers={rows[i].get('speaker') for i in ids if rows[i].get('speaker')}
    chosen=[i for i,r in enumerate(rows) if i in targets or (r.get('speaker') and r['speaker'] in speakers)]
    feats={}
    total=len(chosen)+len(ids)
    for step,i in enumerate(chosen):
        if guard:guard()
        r=rows[i]
        # Overlapping source speech cannot safely be analysed as one actor.
        if any(j!=i and min(r['end'],q['end'])-max(r['start'],q['start'])>.18 for j,q in enumerate(rows)):
            feats[i]=None
        else:
            try:feats[i]=analyse_line(path,r)
            except (OSError,ValueError,RuntimeError):feats[i]=None
        if progress:progress(step+1,total)
    by={}
    for i,f in feats.items():
        who=rows[i].get('speaker')
        if who and f:
            by.setdefault(who,[]).append(f)
    bases={who:baseline(values) for who,values in by.items()}
    result=[]
    for k,i in enumerate(ids):
        if guard:guard()
        row=rows[i]
        f=feats.get(i)
        cue=recommend(path,row,profiles,legacy,feat=f or False,base=bases.get(row.get('speaker')))
        result.append((i,cue,'Clear voiced audio' if f else 'Short, overlapping or unclear audio'))
        if progress:progress(len(chosen)+k+1,total)
    return result

def editor_route(row,engine,mode):
    """Local editor override. The main Takes screen still uses its global engine."""
    selection=row.get('editor_voice','')
    if selection.startswith('Mithi / '):
        row.update(_engine='Mithi',mithi_voice=selection.split(' / ',1)[1],sv_mode='Clone')
    elif selection in ('Svara / Telugu (Male)','Svara / Telugu (Female)'):
        row.update(_engine='Svara',sv_mode=selection.split(' / ',1)[1])
    else:
        row.update(_engine=engine,sv_mode=mode)
    row['_editor_delivery']=True
    if selection:row['match']=0
    if plan(row)[1]==0:
        row.update(strength=0,emotion='Natural',match=0)
    return row

def conversational(row):
    t=spoken(row)
    if override(row):return t
    name,k,_=plan(row)
    if not k:
        t=re.sub(r'[?？][?？!！]+','?',t)
        return re.sub(r'[!！]+(?=\s|$)','.',t)
    if k<55:
        return re.sub(r'[!！]+(?=\s|$)','.',t)
    if name in ('angry','urgent','shouting','furious','determined','commanding','excited','joyful'):
        if t.endswith(('?','？')):return t
        return t.rstrip('!！.।…')+'!'
    return wording(row)

def delivery_rate(row):
    name,k,_=plan(row)
    rates={'calm':-.04,'sad':-.07,'tender':-.05,'heartbroken':-.08,'hesitant':-.06,
           'angry':.04,'urgent':.09,'excited':.06,'joyful':.04,'worried':.035,
           'shouting':.03,'furious':.05,'commanding':-.025,'whisper':-.04}
    return 1+rates.get(name,0)*k/100
