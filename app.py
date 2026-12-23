import asyncio, json, os, shutil, subprocess, uuid
from datetime import datetime
from pathlib import Path
from typing import Optional
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT=Path(__file__).parent
STATIC=ROOT/"static"
OUT=ROOT/"outputs"
OUT.mkdir(exist_ok=True)
LIBRARY=OUT/"library.json"

# Optional public/private Hugging Face Gradio Spaces. Keep tokens on the server.
HF_TOKEN=os.getenv("HF_TOKEN","")
STABILITY_API_KEY=os.getenv("STABILITY_API_KEY","").strip()
ELEVENLABS_API_KEY=os.getenv("ELEVENLABS_API_KEY","").strip()
FREE_AI_API_KEY=os.getenv("FREE_AI_API_KEY","").strip()
ELEVENLABS_MUSIC_MODEL=os.getenv("ELEVENLABS_MUSIC_MODEL","music_v2_5").strip()
STABILITY_AUDIO_MODEL=os.getenv("STABILITY_AUDIO_MODEL","stable-audio-2.5").strip()
MUSIC_SPACE_URL=os.getenv("MUSIC_SPACE_URL","").strip()
VIDEO_SPACE_URL=os.getenv("VIDEO_SPACE_URL","FrameAI4687/Omni-Video-Factory").strip()
MUSIC_SPACE_API=os.getenv("MUSIC_SPACE_API","auto")
VIDEO_SPACE_API=os.getenv("VIDEO_SPACE_API","auto")
MUSIC_SPACE_ARGS=os.getenv("MUSIC_SPACE_ARGS_JSON",'["$prompt"]')
VIDEO_SPACE_ARGS=os.getenv("VIDEO_SPACE_ARGS_JSON",'[null,null,"$scene_prompt","$duration","Image-to-Video",true,42,true,512,768,null]')
VIDEO_SCENE_SECONDS=int(os.getenv("VIDEO_SCENE_SECONDS","20"))
VIDEO_90_SCENES=5
VIDEO_FALLBACK_SPACES=[x.strip() for x in os.getenv("VIDEO_FALLBACK_SPACES","").split(",") if x.strip()]
MUSIC_FALLBACK_SPACES=[x.strip() for x in os.getenv("MUSIC_FALLBACK_SPACES","").split(",") if x.strip()]

# Optional custom HTTP inference endpoints (JSON in, raw media bytes out).
MUSICGEN_URL=os.getenv("MUSICGEN_URL","").rstrip("/")
VOCAL_URL=os.getenv("VOCAL_URL","").rstrip("/")
VIDEO_URL=os.getenv("VIDEO_URL","").rstrip("/")
BEAT_URL=os.getenv("BEAT_URL","").rstrip("/")

app=FastAPI(title="D-rockin&rollin",version="1.1.0")

# Permit the GitHub Pages frontend (and any explicitly configured frontend URL) to call this API.
default_origins="https://drock21x.github.io,https://localhost,http://localhost,capacitor://localhost,ionic://localhost"
allowed_origins=[x.strip() for x in os.getenv("CORS_ALLOW_ORIGINS",default_origins).split(",") if x.strip()]
app.add_middleware(CORSMiddleware,allow_origins=allowed_origins,allow_credentials=False,allow_methods=["GET","POST","DELETE","OPTIONS"],allow_headers=["Content-Type","Authorization"])

class GenerateRequest(BaseModel):
    prompt:str=Field(min_length=1,max_length=3000)
    style:Optional[str]=""
    duration:int=Field(default=12,ge=1,le=180)
    lyrics:Optional[str]=Field(default="",max_length=5000)
    title:Optional[str]=Field(default="",max_length=120)
    mode:Optional[str]="song"

def read_library():
    try:
        data=json.loads(LIBRARY.read_text(encoding="utf-8"))
        return data if isinstance(data,list) else []
    except (ValueError,OSError):
        return []

def save_project(filename,kind,req,extra=None):
    item={"id":uuid.uuid4().hex[:12],"title":(req.title or "").strip() or req.prompt[:48],
          "kind":kind,"prompt":req.prompt,"style":req.style or "","filename":filename,
          "url":f"/outputs/{filename}","created_at":datetime.now().isoformat(timespec="seconds"),
          "extra":extra or {}}
    projects=read_library()
    projects.insert(0,item)
    LIBRARY.write_text(json.dumps(projects[:200],indent=2),encoding="utf-8")
    return item

def find_output_path(value):
    """Find a downloaded media file in common Gradio Client return shapes."""
    if isinstance(value,str):
        p=Path(value)
        if p.is_file():
            return p
    elif isinstance(value,dict):
        for key in ("path","name","video","audio"):
            if key in value:
                found=find_output_path(value[key])
                if found: return found
        for item in value.values():
            found=find_output_path(item)
            if found: return found
    elif isinstance(value,(list,tuple)):
        for item in value:
            found=find_output_path(item)
            if found: return found
    else:
        path=getattr(value,"path",None)
        if path:
            return find_output_path(path)
    return None

def _save_gradio_result(result, default_ext):
    source=find_output_path(result)
    if source is None:
        raise ValueError('The Space did not return a downloadable media file.')
    ext=source.suffix or default_ext
    name=uuid.uuid4().hex+ext
    shutil.copyfile(source,OUT/name)
    return name

def call_gradio_space(space_url,api_name,args_json,payload,label,default_ext):
    try:
        from gradio_client import Client
    except ImportError:
        raise HTTPException(503,detail='Install gradio_client to use cloud Spaces (see requirements.txt).')
    try:
        client=Client(space_url,hf_token=HF_TOKEN or None,verbose=False)
        if api_name in ('auto','music_auto','video_auto'):
            info=client.view_api(return_format='dict')
            endpoints=info.get('named_endpoints',{}) if isinstance(info,dict) else {}
            candidates=[]
            for endpoint_name, endpoint in endpoints.items():
                params=endpoint.get('parameters',[]) or []
                returns=endpoint.get('returns',[]) or []
                labels=' '.join(str(p.get('label','')) for p in params).lower()
                output_labels=' '.join(str(p.get('label',''))+' '+str(p.get('component','')) for p in returns).lower()
                is_music = label.lower().startswith('music')
                score=0
                if 'prompt' in labels or 'description' in labels: score += 4
                if is_music:
                    if any(word in output_labels for word in ('audio','music','file')): score += 5
                    if any(word in endpoint_name.lower() for word in ('music','audio','generate','predict')): score += 2
                else:
                    if any(word in labels for word in ('scene count','number of scenes','seconds per scene','resolution')): score += 3
                    if any(word in output_labels for word in ('video','file')): score += 4
                    if any(word in endpoint_name.lower() for word in ('text','video','generate','submit')): score += 2
                if score >= 6: candidates.append((score,endpoint_name,params))
            if not candidates:
                available=', '.join(endpoints.keys()) or 'no named endpoints'
                raise ValueError(f'Could not identify a {label} generation endpoint. Available endpoints: '+available)
            candidates.sort(reverse=True,key=lambda item:item[0])
            _, selected_name, params=candidates[0]
            prompt=payload.get('prompt','') if is_music else payload.get('scene_prompt',payload.get('prompt',''))
            args=[]
            for param in params:
                label_text=str(param.get('label','')).lower().replace('_',' ')
                default=param.get('parameter_default',None)
                if 'prompt' in label_text or 'description' in label_text: value=prompt
                elif is_music and 'duration' in label_text: value=min(30,max(1,int(payload.get('duration',12))))
                elif is_music and 'lyrics' in label_text: value=payload.get('lyrics','') or None
                elif is_music and 'model' in label_text: value=default or 'facebook/musicgen-small'
                elif is_music and any(word in label_text for word in ('melody','audio input','upload')): value=None
                elif not is_music and ('scene count' in label_text or 'number of scenes' in label_text): value=4
                elif not is_music and ('seconds per scene' in label_text or 'scene duration' in label_text): value=5
                elif not is_music and 'resolution' in label_text: value=512
                elif not is_music and ('mode' in label_text or 'task' in label_text): value='Text to Video'
                elif not is_music and 'auto prompt' in label_text: value=False
                elif not is_music and 'manual prompt' in label_text: value=True
                elif not is_music and any(word in label_text for word in ('image','upload','file','video input')): value=None
                elif not is_music and 'aspect' in label_text: value='16:9'
                else: value=default
                args.append(value)
            result=client.predict(*args,api_name=selected_name)
        else:
            templates=json.loads(args_json)
            if not isinstance(templates,list): raise ValueError('Space arguments must be a JSON array.')
            values={'$prompt':payload.get('prompt',''),'$style':payload.get('style',''),'$duration':payload.get('duration',12),'$lyrics':payload.get('lyrics',''),'$title':payload.get('title',''),'$mode':payload.get('mode','song'),'$scene_prompt':payload.get('scene_prompt',payload.get('prompt',''))}
            args=[values.get(v,v) if isinstance(v,str) else v for v in templates]
            result=client.predict(*args,api_name=api_name)
        return _save_gradio_result(result,default_ext)
    except HTTPException:
        raise
    except Exception as exc:
        message=str(exc)
        lowered=message.lower()
        if any(term in lowered for term in ("exceeded your zerogpu runs limit","exceeded your zerogpu quota","zerogpu quota","quota exceeded","daily limit","usage limit","rate limit","too many requests","http 429","status code: 429")):
            raise HTTPException(429,detail=f'{label} provider usage limit reached: {message[:240]}. The app will not switch providers to bypass a usage quota. Please wait for the provider quota to reset.')
        raise HTTPException(502,detail=f'{label} cloud Space failed: {message[:240]}')

async def call_engine(url,payload,label,default_ext,space_url="",api_name="/predict",args_json='["$prompt"]'):
    if space_url:
        return await asyncio.to_thread(call_gradio_space,space_url,api_name,args_json,payload,label,default_ext)
    if not url:
        raise HTTPException(503,detail=f"{label} AI engine is not configured. Add a cloud Space URL or compatible HTTP endpoint in the server environment.")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(900,connect=15)) as client:
            response=await client.post(url,json=payload)
            response.raise_for_status()
            if not response.content:
                raise HTTPException(502,detail=f"{label} engine returned an empty file.")
            ctype=response.headers.get("content-type","").lower()
            ext=".mp4" if "video/mp4" in ctype else ".webm" if "video/webm" in ctype else ".mp3" if "mpeg" in ctype else ".wav" if "audio" in ctype or "wav" in ctype else default_ext
            name=uuid.uuid4().hex+ext
            (OUT/name).write_bytes(response.content)
            return name
    except HTTPException:
        raise
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise HTTPException(429,detail=f"{label} provider usage limit reached. The app will not switch providers to bypass a usage quota. Please wait for the quota to reset.")
        raise HTTPException(502,detail=f"{label} provider returned HTTP {exc.response.status_code}.")
    except httpx.HTTPError as exc:
        raise HTTPException(502,detail=f"Could not reach {label} engine ({exc.__class__.__name__}).")


async def call_stability_music(payload, label="music", default_ext=".mp3"):
    """Generate original instrumental music with Stability AI; API key stays server-side."""
    if not STABILITY_API_KEY:
        raise HTTPException(503,detail="Stability AI is selected, but STABILITY_API_KEY is not configured on the server.")
    headers={"Authorization":f"Bearer {STABILITY_API_KEY}","Accept":"audio/*"}
    data={
        "prompt":str(payload.get("prompt",""))[:10000],
        "model":STABILITY_AUDIO_MODEL,
        "duration":str(max(5,min(30,int(payload.get("duration",30))))),
        "output_format":"mp3",
    }
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(900,connect=20),follow_redirects=True) as client:
            response=await client.post("https://api.stability.ai/v2beta/audio/stable-audio-2/text-to-audio",headers=headers,data=data)
            if response.status_code == 202:
                try: generation_id=response.json().get("id")
                except ValueError: generation_id=None
                if not generation_id:
                    raise HTTPException(502,detail="Stability AI did not return a generation ID.")
                for _ in range(60):
                    await asyncio.sleep(5)
                    result=await client.get(f"https://api.stability.ai/v2beta/audio/results/{generation_id}",headers=headers)
                    if result.status_code == 202:
                        continue
                    if result.status_code == 200 and result.content:
                        response=result
                        break
                    raise HTTPException(502,detail=f"Stability AI result retrieval failed (HTTP {result.status_code}).")
                else:
                    raise HTTPException(504,detail="Stability AI generation timed out while processing.")
            if response.status_code >= 400:
                detail=response.text[:300]
                if response.status_code == 401:
                    raise HTTPException(503,detail="Stability AI rejected the server API key. Check STABILITY_API_KEY.")
                if response.status_code == 402:
                    raise HTTPException(402,detail="Stability AI account has no generation credits remaining.")
                if response.status_code == 429:
                    raise HTTPException(429,detail="Stability AI rate limit reached. Please wait and retry.")
                raise HTTPException(502,detail=f"Stability AI returned HTTP {response.status_code}: {detail}")
            if not response.content:
                raise HTTPException(502,detail="Stability AI returned an empty audio file.")
            ext=".mp3" if "mpeg" in response.headers.get("content-type","").lower() else ".wav"
            name=uuid.uuid4().hex+ext
            (OUT/name).write_bytes(response.content)
            return name
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        raise HTTPException(502,detail=f"Could not reach Stability AI ({exc.__class__.__name__}).")


async def call_elevenlabs_music(payload,label="music",default_ext=".mp3"):
    """Generate full songs with optional sung vocals using Eleven Music."""
    if not ELEVENLABS_API_KEY:
        raise HTTPException(503,detail="Vocal song generation is not enabled yet. An ElevenLabs Music API key must be configured on the server by its account owner.")
    instrumental=str(payload.get("mode","song")).lower() in ("instrumental","instrumental_only")
    prompt=str(payload.get("prompt","")).strip()
    lyrics=str(payload.get("lyrics","") or "").strip()
    if not instrumental:
        prompt += "\\n\\nCreate a complete song with clearly audible sung vocals. "
        if lyrics:
            prompt += "Use these user-provided original lyrics exactly, preserving the section labels and wording:\\n" + lyrics
        else:
            prompt += "Write original lyrics that fit the theme and sing them; include verses and a memorable chorus."
    body={"prompt":prompt[:4100],"music_length_ms":max(3000,min(600000,int(payload.get("duration",30))*1000)),
          "model_id":ELEVENLABS_MUSIC_MODEL,"force_instrumental":instrumental}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(900,connect=20)) as client:
            response=await client.post("https://api.elevenlabs.io/v1/music?output_format=mp3_48000_192",
                headers={"xi-api-key":ELEVENLABS_API_KEY,"Content-Type":"application/json","Accept":"audio/mpeg"},
                json=body)
            if response.status_code >= 400:
                if response.status_code in (401,403):
                    raise HTTPException(503,detail="ElevenLabs rejected the configured API key or the account does not have Music API access.")
                if response.status_code == 429:
                    raise HTTPException(429,detail="ElevenLabs Music usage limit reached. Please wait before trying again.")
                raise HTTPException(502,detail=f"ElevenLabs Music returned HTTP {response.status_code}: {response.text[:240]}")
            if not response.content or "json" in response.headers.get("content-type","").lower():
                raise HTTPException(502,detail="ElevenLabs Music did not return an audio file.")
            name=uuid.uuid4().hex+".mp3"
            (OUT/name).write_bytes(response.content)
            return name
    except HTTPException:
        raise
    except httpx.HTTPError as exc:
        raise HTTPException(502,detail=f"Could not reach ElevenLabs Music ({exc.__class__.__name__}).")


async def call_free_ai_music(payload,label="music",default_ext=".mp3"):
    """Generate music via Free.ai. The API key remains server-side."""
    if not FREE_AI_API_KEY:
        raise HTTPException(503,detail="FREE_AI_API_KEY is not configured on the server.")
    prompt=str(payload.get("prompt","")).strip()
    lyrics=str(payload.get("lyrics","") or "").strip()
    instrumental=str(payload.get("mode","song")).lower() in ("instrumental","instrumental_only")
    if instrumental:
        prompt += "\\n\\nCreate an instrumental track with no vocals."
    else:
        prompt += "\\n\\nCreate a complete song with clearly audible sung vocals."
        if lyrics:
            prompt += "\\nUse these lyrics as the vocal content: " + lyrics
        else:
            prompt += " Write original lyrics and sing them."
    headers={"Authorization":f"Bearer {FREE_AI_API_KEY}","Content-Type":"application/json","Accept":"application/json"}
    body={"prompt":prompt[:10000],"duration":max(5,min(30,int(payload.get("duration",30))))}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(900,connect=20),follow_redirects=True) as client:
            response=await client.post("https://api.free.ai/v1/music/generate/",headers=headers,json=body)
            if response.status_code in (401,403):
                raise HTTPException(503,detail="Free.ai rejected the configured API key. Check FREE_AI_API_KEY.")
            if response.status_code == 402:
                raise HTTPException(402,detail="Free.ai token balance is exhausted. Wait for the free daily allowance to reset; the app will not purchase tokens.")
            if response.status_code == 429:
                raise HTTPException(429,detail="Free.ai request limit reached. Please wait and retry.")
            if response.status_code == 503:
                raise HTTPException(503,detail="Free.ai music engine is temporarily busy. Try again later.")
            response.raise_for_status()
            try:
                data=response.json()
            except ValueError:
                data={}
            def find_value(obj,keys):
                if isinstance(obj,dict):
                    for key in keys:
                        value=obj.get(key)
                        if isinstance(value,str) and value.strip(): return value
                    for value in obj.values():
                        found=find_value(value,keys)
                        if found: return found
                elif isinstance(obj,list):
                    for value in obj:
                        found=find_value(value,keys)
                        if found: return found
                return None
            media_url=find_value(data,("output_url","audio_url","music_url","download_url","url"))
            job_id=find_value(data,("job_id","task_id","id"))
            if not media_url and job_id:
                for _ in range(120):
                    await asyncio.sleep(3)
                    status=await client.get(f"https://api.free.ai/v1/status/{job_id}/",headers=headers)
                    status.raise_for_status()
                    try: status_data=status.json()
                    except ValueError: status_data={}
                    media_url=find_value(status_data,("output_url","audio_url","music_url","download_url","url"))
                    state=str(find_value(status_data,("status","state")) or "").lower()
                    if media_url or state in ("completed","complete","succeeded","success","done"): break
                    if state in ("failed","error","cancelled"):
                        raise HTTPException(502,detail="Free.ai music generation job failed.")
            if not media_url:
                raise HTTPException(502,detail="Free.ai returned no playable audio URL.")
            if media_url.startswith("/"): media_url="https://api.free.ai"+media_url
            if not media_url.startswith(("https://","http://")):
                raise HTTPException(502,detail="Free.ai returned an invalid audio URL.")
            audio=await client.get(media_url)
            audio.raise_for_status()
            if not audio.content: raise HTTPException(502,detail="Free.ai returned an empty audio file.")
            ext=".wav" if "wav" in audio.headers.get("content-type","").lower() else ".mp3"
            name=uuid.uuid4().hex+ext
            (OUT/name).write_bytes(audio.content)
            return name
    except HTTPException:
        raise
    except httpx.HTTPStatusError as exc:
        raise HTTPException(502,detail=f"Free.ai music request/download failed (HTTP {exc.response.status_code}).")
    except httpx.HTTPError as exc:
        raise HTTPException(502,detail=f"Could not reach Free.ai music ({exc.__class__.__name__}).")


async def call_music_engine_with_fallback(payload,label="music",default_ext=".mp3"):
    # Prefer Free.ai when its free daily-token API key is configured.
    if FREE_AI_API_KEY:
        return await call_free_ai_music(payload,label,default_ext)
    if ELEVENLABS_API_KEY:
        return await call_elevenlabs_music(payload,label,default_ext)
    if STABILITY_API_KEY:
        return await call_stability_music(payload,label,default_ext)
    if MUSICGEN_URL:
        return await call_engine(MUSICGEN_URL,payload,label,default_ext)
    raise HTTPException(503,detail="No music-generation provider is ready. Configure ELEVENLABS_API_KEY for sung vocals and full songs, or STABILITY_API_KEY for instrumentals.")


async def call_video_engine_with_fallback(payload,label="video",default_ext=".mp4"):
    # Fail over only for outages/runtime errors. Never hop providers to evade a quota.
    providers=[]
    if VIDEO_SPACE_URL:
        providers.append(("space",VIDEO_SPACE_URL,VIDEO_SPACE_API,VIDEO_SPACE_ARGS))
    for space in VIDEO_FALLBACK_SPACES:
        if space and space != VIDEO_SPACE_URL:
            providers.append(("space",space,"auto",'["$scene_prompt"]'))
    if VIDEO_URL:
        providers.append(("http",VIDEO_URL,"",""))
    if not providers:
        raise HTTPException(503,detail="No video provider is configured.")
    failures=[]
    for kind,url,api,args in providers:
        try:
            if kind=="space":
                return await call_engine("",payload,label,default_ext,url,api,args)
            return await call_engine(url,payload,label,default_ext)
        except HTTPException as exc:
            if exc.status_code == 429:
                raise
            failures.append(f"{url}: {exc.detail}")
            if exc.status_code not in (502,503,504):
                raise
    raise HTTPException(503,detail="All configured video providers are temporarily unavailable. "+ " | ".join(failures)[:500])

@app.get("/api/health")
async def health():
    return {"ok":True,"app":"D-rockin&rollin"}

async def probe_gradio_space(space_url):
    if not space_url:
        return False
    def check():
        from gradio_client import Client
        client=Client(space_url,hf_token=HF_TOKEN or None,verbose=False)
        info=client.view_api(return_format="dict")
        endpoints=info.get("named_endpoints",{}) if isinstance(info,dict) else {}
        return bool(endpoints)
    try:
        return await asyncio.wait_for(asyncio.to_thread(check),timeout=18)
    except Exception:
        return False


async def any_space_reachable(primary,fallbacks):
    spaces=[]
    if primary:
        spaces.append(primary)
    spaces.extend(x for x in fallbacks if x and x not in spaces)
    if not spaces:
        return False
    checks=await asyncio.gather(*(probe_gradio_space(x) for x in spaces))
    return any(checks)


@app.get("/api/engines")
async def engines():
    # Report AI generation availability from configured model endpoints.
    music_configured=bool(FREE_AI_API_KEY or ELEVENLABS_API_KEY or STABILITY_API_KEY or MUSICGEN_URL)
    video_configured=bool(VIDEO_SPACE_URL or VIDEO_FALLBACK_SPACES or VIDEO_URL)
    music_live=music_configured
    video_live=await any_space_reachable(VIDEO_SPACE_URL,VIDEO_FALLBACK_SPACES) if VIDEO_SPACE_URL or VIDEO_FALLBACK_SPACES else bool(VIDEO_URL)
    return {"music":music_live,"music_configured":music_configured,
            "vocals":bool(FREE_AI_API_KEY or ELEVENLABS_API_KEY or VOCAL_URL),
            "video":video_live,"video_configured":video_configured,
            "beat":bool(music_live or BEAT_URL or MUSICGEN_URL),
            "music_video":bool(music_live and video_live),
            "music_provider":"Free.ai · AI vocals + instrumentals" if FREE_AI_API_KEY else "Eleven Music · vocals + instrumentals" if ELEVENLABS_API_KEY else "Stability AI · instrumentals" if STABILITY_API_KEY else "Music API key required" if not MUSICGEN_URL else "Custom AI music endpoint",
            "video_provider":"Omni Video Factory · Hugging Face Space" if video_live and (VIDEO_SPACE_URL or VIDEO_FALLBACK_SPACES) else "Custom HTTP" if video_live else "Configured but unavailable" if video_configured else "Not configured"}

@app.post("/api/music")
async def music(req:GenerateRequest):
    # Generate original audio through the configured AI music model.
    # Catalog search remains a separate, explicitly labeled fallback endpoint.
    name=await call_music_engine_with_fallback(req.model_dump(),"music",".wav")
    item=save_project(name,"music",req,{"provider":"Free.ai" if FREE_AI_API_KEY else "Eleven Music" if ELEVENLABS_API_KEY else "Stability AI" if STABILITY_API_KEY else MUSICGEN_URL or "configured AI music engine"})
    return {"ok":True,"file":item["url"],"provider":"AI music generation","project":item}

@app.post("/api/music-library")
async def music_library(req:GenerateRequest):
    """Find a playable, credited catalog track when AI generation is unavailable.
    This is licensed catalog search, not custom AI generation.
    """
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20,connect=8),follow_redirects=True) as client:
            response=await client.get(
                "https://soundfreely.com/api/v1/recommend",
                params={"brief":req.prompt,"duration":max(5,min(3600,req.duration)),"limit":5}
            )
            response.raise_for_status()
            body=response.json()
        entries=body.get("data",[]) if isinstance(body,dict) else []
        if not entries:
            raise HTTPException(503,detail="No matching catalog tracks are available right now.")
        chosen=next((x for x in entries if x.get("streamUrl") or (x.get("track") or {}).get("streamUrl")),None)
        if not chosen:
            raise HTTPException(502,detail="The music catalog did not return a playable stream.")
        track=chosen.get("track") or {}
        stream=chosen.get("streamUrl") or track.get("streamUrl")
        credit=chosen.get("credit") or track.get("credit") or ""
        title=track.get("title") or chosen.get("title") or "SoundFreely track"
        project={"id":uuid.uuid4().hex[:12],"title":title,"kind":"music-library",
                 "prompt":req.prompt,"style":req.style or "","filename":None,"url":stream,
                 "created_at":datetime.now().isoformat(timespec="seconds"),
                 "extra":{"provider":"SoundFreely catalog","credit":credit,
                          "note":"Licensed catalog selection; not custom AI-generated music."}}
        projects=read_library()
        projects.insert(0,project)
        LIBRARY.write_text(json.dumps(projects[:200],indent=2),encoding="utf-8")
        return {"ok":True,"file":stream,"credit":credit,"provider":"SoundFreely catalog",
                "note":"This is an existing licensed catalog track selected to match your prompt, not a newly generated song.","project":project}
    except HTTPException:
        raise
    except (httpx.HTTPError,ValueError,KeyError) as exc:
        raise HTTPException(503,detail=f"Music catalog unavailable: {exc.__class__.__name__}.")

@app.post("/api/video")
async def video(req:GenerateRequest):
    if req.duration != 90:
        name=await call_video_engine_with_fallback(req.model_dump(),"video",".mp4")
        item=save_project(name,'video',req)
        return {'ok':True,'file':item['url'],'project':item}

    if not shutil.which('ffmpeg'):
        raise HTTPException(503,detail='90-second assembly requires FFmpeg on the app server.')
    if not (VIDEO_SPACE_URL or VIDEO_FALLBACK_SPACES or VIDEO_URL):
        raise HTTPException(503,detail='90-second video AI is not configured. Add a running video Space in the server environment.')

    # Omni Video Factory supports up to four scenes at five seconds each per run.
    # Five 20-second generations are assembled and trimmed to exactly 90 seconds.
    scene_directions = [
        'Opening: establish the world, subject, atmosphere, and visual style.',
        'Build: continue the same world and subject with a new camera angle and purposeful motion.',
        'Middle: develop the action and increase visual energy while preserving continuity.',
        'Climax: show the strongest visual moment, with dynamic but coherent movement.',
        'Ending: resolve the action and finish with a deliberate closing shot.'
    ]
    clips=[]
    for index, direction in enumerate(scene_directions, start=1):
        scene_prompt=(f"{req.prompt.strip()}\n\nCreate film segment {index} of {VIDEO_90_SCENES}. {direction} "
                      'Maintain consistent subject identity, setting, lighting, color palette, and cinematic style. This segment should feel like the next part of one film.')
        payload=req.model_dump()
        payload.update({'duration':VIDEO_SCENE_SECONDS,'scene_prompt':scene_prompt,'prompt':scene_prompt,'mode':'Text to Video'})
        clip=await call_video_engine_with_fallback(payload,f'video segment {index}','.mp4')
        clips.append(OUT/clip)

    list_file=OUT/(uuid.uuid4().hex+'_concat.txt')
    final_name=uuid.uuid4().hex+'_90sec.mp4'
    final_path=OUT/final_name
    try:
        list_file.write_text(''.join(f"file '{p.as_posix()}'\n" for p in clips),encoding='utf-8')
        subprocess.run(['ffmpeg','-y','-f','concat','-safe','0','-i',str(list_file),'-t','90','-c:v','libx264','-preset','veryfast','-crf','23','-c:a','aac','-movflags','+faststart',str(final_path)],check=True,capture_output=True,timeout=1200)
    except (subprocess.SubprocessError,OSError) as exc:
        raise HTTPException(502,detail=f'Video segments were generated but could not be assembled: {str(exc)[:180]}')
    finally:
        list_file.unlink(missing_ok=True)
    item=save_project(final_name,'video-90s',req,{'segments':len(clips),'segment_seconds':VIDEO_SCENE_SECONDS})
    return {'ok':True,'file':item['url'],'project':item,'duration':90,'segments':len(clips)}

@app.post("/api/music-video")
async def music_video(req:GenerateRequest):
    video_name=await call_engine(VIDEO_URL,req.model_dump(),"video",".mp4",VIDEO_SPACE_URL,VIDEO_SPACE_API,VIDEO_SPACE_ARGS)
    audio_payload=req.model_dump()
    audio_payload["mode"]="song"
    audio_name=await call_music_engine_with_fallback(audio_payload,"music",".wav")
    final_name=uuid.uuid4().hex+".mp4"
    final_path=OUT/final_name
    if shutil.which("ffmpeg"):
        try:
            subprocess.run(["ffmpeg","-y","-i",str(OUT/video_name),"-i",str(OUT/audio_name),
             "-map","0:v:0","-map","1:a:0","-c:v","copy","-shortest","-c:a","aac",str(final_path)],
             check=True,capture_output=True,timeout=300)
            item=save_project(final_name,"music-video",req,{"audio":audio_name,"video":video_name})
            return {"ok":True,"file":item["url"],"project":item}
        except (subprocess.SubprocessError,OSError):
            pass
    item=save_project(video_name,"music-video-parts",req,{"audio":audio_name,"video":video_name})
    return {"ok":True,"file":f"/outputs/{video_name}","audio_file":f"/outputs/{audio_name}",
            "note":"Video and soundtrack were generated separately. Install FFmpeg to combine them automatically.",
            "project":item}

@app.get("/api/projects")
async def projects():
    return {"projects":read_library()}

@app.delete("/api/projects/{project_id}")
async def delete_project(project_id:str):
    projects=read_library()
    if not any(p.get("id")==project_id for p in projects):
        raise HTTPException(404,detail="Project not found")
    LIBRARY.write_text(json.dumps([p for p in projects if p.get("id")!=project_id],indent=2))
    return {"ok":True}

@app.get("/outputs/{filename}")
async def output(filename:str):
    path=(OUT/Path(filename).name).resolve()
    if OUT.resolve() not in path.parents or not path.is_file():
        raise HTTPException(404,detail="File not found")
    return FileResponse(path)

app.mount("/",StaticFiles(directory=STATIC,html=True),name="static")
