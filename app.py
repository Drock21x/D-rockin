import json, os, shutil, subprocess, uuid
from datetime import datetime
from pathlib import Path
from typing import Optional
import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT=Path(__file__).parent
STATIC=ROOT/"static"
OUT=ROOT/"outputs"
OUT.mkdir(exist_ok=True)
LIBRARY=OUT/"library.json"
MUSICGEN_URL=os.getenv("MUSICGEN_URL","").rstrip("/")
VOCAL_URL=os.getenv("VOCAL_URL","").rstrip("/")
VIDEO_URL=os.getenv("VIDEO_URL","").rstrip("/")
BEAT_URL=os.getenv("BEAT_URL","").rstrip("/")
app=FastAPI(title="D-rockin&rollin",version="1.0.0")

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

async def call_engine(url,payload,label,default_ext):
    if not url:
        raise HTTPException(503,detail=f"{label} AI engine is not configured on the server. See README.md.")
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
    except httpx.HTTPError as exc:
        raise HTTPException(502,detail=f"Could not reach {label} engine ({exc.__class__.__name__}).")

@app.get("/api/health")
async def health():
    return {"ok":True,"app":"D-rockin&rollin"}

@app.get("/api/engines")
async def engines():
    return {"music":bool(MUSICGEN_URL or VOCAL_URL),"vocals":bool(VOCAL_URL),
            "video":bool(VIDEO_URL),"beat":bool(BEAT_URL or MUSICGEN_URL),
            "music_video":bool(VIDEO_URL and (VOCAL_URL or MUSICGEN_URL))}

@app.post("/api/music")
async def music(req:GenerateRequest):
    mode=(req.mode or "song").lower()
    url=VOCAL_URL if mode in ("song","rap","vocals") and VOCAL_URL else BEAT_URL if mode=="beat" and BEAT_URL else MUSICGEN_URL
    name=await call_engine(url,req.model_dump(),"music",".wav")
    item=save_project(name,mode,req)
    return {"ok":True,"file":item["url"],"project":item}

@app.post("/api/video")
async def video(req:GenerateRequest):
    name=await call_engine(VIDEO_URL,req.model_dump(),"video",".mp4")
    item=save_project(name,"video",req)
    return {"ok":True,"file":item["url"],"project":item}

@app.post("/api/music-video")
async def music_video(req:GenerateRequest):
    video_name=await call_engine(VIDEO_URL,req.model_dump(),"video",".mp4")
    audio_payload=req.model_dump()
    audio_payload["mode"]="song"
    audio_name=await call_engine(VOCAL_URL or MUSICGEN_URL,audio_payload,"music",".wav")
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
