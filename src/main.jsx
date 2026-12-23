import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Music2, Video, AudioLines, Play, Square, Sparkles, Disc3, Library, Settings2, LoaderCircle, WandSparkles } from 'lucide-react';
import './style.css';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');
const apiUrl = (path) => `${API_BASE}${path}`;
const mediaUrl = (path) => (path && (path.startsWith('https://') || path.startsWith('http://'))) ? path : apiUrl(path);

function App() {
  const [tab,setTab]=useState('music');
  const [prompt,setPrompt]=useState('');
  const [musicMode,setMusicMode]=useState('vocals');
  const [lyrics,setLyrics]=useState('');
  const [status,setStatus]=useState('Checking AI connections…');
  const [health,setHealth]=useState(null);
  const [busy,setBusy]=useState(false);
  const [result,setResult]=useState(null);
  const [history,setHistory]=useState([]);
  const [tempo,setTempo]=useState(110);
  const [videoDuration,setVideoDuration]=useState(90);
  const [playing,setPlaying]=useState(false);
  const [error,setError]=useState('');

  useEffect(()=>{fetch(apiUrl('/api/health')).then(r=>r.json()).then(()=>setStatus('Studio ready')).catch(()=>setStatus('Start the model server to enable AI generation'));fetch(apiUrl('/api/engines')).then(r=>r.json()).then(d=>setHealth(d)).catch(()=>setHealth(null));fetch(apiUrl('/api/projects')).then(r=>r.json()).then(d=>setHistory((d.projects||[]).map(p=>({type:p.kind,prompt:p.prompt,id:p.id,date:p.created_at,file:p.url ? mediaUrl(p.url) : null})))) .catch(()=>{})},[]);
  async function generate() {
    if(!prompt.trim()) return;
    setBusy(true); setResult(null); setError(''); setStatus('Sending your idea to the AI model…');
    try {
      const r=await fetch(apiUrl(tab==='music'?'/api/music':'/api/video'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt,style:'',duration:tab==='music'?30:videoDuration,lyrics:tab==='music'&&musicMode==='vocals'?lyrics:'',title:'',mode:tab==='music'?musicMode:'video'})});
      const d=await r.json();
      if(!r.ok) throw new Error(d.detail||d.error||'Generation could not start');
      setResult(d);
      setHistory(h=>[{type:tab,prompt,id:d.project?.id||'saved',date:new Date().toLocaleString()},...h]);
      setStatus('Creation saved to your projects');
    } catch(e){setError(e.message);setStatus('Generation failed — see details below')}
    finally{setBusy(false)}
  }
  async function useMusicLibrary() {
    setBusy(true); setError(''); setResult(null); setStatus('Finding a playable licensed track…');
    try {
      const r=await fetch(apiUrl('/api/music-library'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({prompt,style:'',duration:30,lyrics:'',title:'',mode:'song'})});
      const d=await r.json();
      if(!r.ok) throw new Error(d.detail||'Music catalog search failed');
      setResult(d);
      setHistory(h=>[{type:'music-library',prompt,id:d.project?.id||'saved',date:new Date().toLocaleString(),file:d.file},...h]);
      setStatus('Licensed catalog track ready');
    } catch(e) { setError(e.message); setStatus('Music catalog unavailable'); }
    finally { setBusy(false); }
  }
  async function poll() { if(!result?.file) return; setStatus('Your generated file is ready'); }
  return <main className="shell">
    <header><div className="brand"><div className="logo"><AudioLines size={25}/></div><div><h1>D-rockin<span>&</span>rollin</h1><p>YOUR AI MUSIC & VIDEO STUDIO</p></div></div><div className="live"><i/> {status}</div></header>
    <section className="hero"><div className="eyebrow"><Sparkles size={14}/> CREATE WITH AI</div><h2>Turn your ideas<br/><em>into sound & vision.</em></h2><p>Build beats, dream up songs, and bring music videos to life with AI.</p></section>
    <nav>{[['music',Music2,'Music lab'],['video',Video,'Video lab'],['beats',Disc3,'Beat pad'],['library',Library,'My projects']].map(([id,Icon,label])=><button className={tab===id?'active':''} onClick={()=>setTab(id)} key={id}><Icon size={17}/>{label}</button>)}</nav>
    {tab==='music'||tab==='video'?<section className="panel">
      <div className="panel-title"><div className="round"><WandSparkles/></div><div><h3>{tab==='music'?'AI music creator':'AI video creator'}</h3><p>{tab==='music'?'Create a complete song with AI singing, or switch to instrumental mode.':'Describe the visuals you want to see.'}</p></div></div>
      {tab==='music'&&<div className="duration-choice"><label htmlFor="music-mode">SONG TYPE</label><select id="music-mode" value={musicMode} onChange={e=>setMusicMode(e.target.value)}><option value="vocals">Full song with AI vocals</option><option value="instrumental">Instrumental only</option></select><small>Vocal mode can sing your lyrics or write original lyrics from your idea.</small></div>}
      <label>{tab==='music'?'YOUR MUSIC IDEA':'YOUR VIDEO IDEA'}</label>
      <textarea value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder={tab==='music'?'Example: An upbeat rock anthem with electric guitar, powerful drums, and an unforgettable chorus…':'Example: A cinematic night drive through a neon city, energetic cuts timed to a rock soundtrack…'}/>
      {tab==='music'&&musicMode==='vocals'&&<div className="duration-choice"><label htmlFor="song-lyrics">YOUR LYRICS (OPTIONAL)</label><textarea id="song-lyrics" value={lyrics} onChange={e=>setLyrics(e.target.value)} placeholder="Leave blank and the AI will write lyrics, or paste your original lyrics here…"/></div>}
      {tab==='video'&&<div className="duration-choice"><label htmlFor="video-duration">VIDEO LENGTH</label><select id="video-duration" value={videoDuration} onChange={e=>setVideoDuration(Number(e.target.value))}><option value={12}>12 seconds · quick clip</option><option value={90}>90 seconds · assembled from five segments</option></select><small>90-second mode requests five 20-second segments and joins them into one MP4. Actual output depends on the video provider.</small></div>}
      <div className="actions"><span>Be descriptive for the best results</span><button className="generate" onClick={generate} disabled={busy||!prompt.trim()}>{busy?<LoaderCircle className="spin"/>:<Sparkles size={17}/>} Generate {tab==='music'?(musicMode==='vocals'?'song with vocals':'instrumental music'):'video'}</button></div>
      {error&&<div className="result error" role="alert"><b>Generation failed</b><p>{error}</p>{tab==='music'&&<button className="generate" onClick={useMusicLibrary} disabled={busy}>Find a playable licensed music track instead</button>}</div>}{result&&<div className="result"><b>Your {tab==='music'?'audio':'video'} is ready</b>{result.file&&<><p><a href={mediaUrl(result.file)} target='_blank' rel='noreferrer'>Open or download {result.provider==='SoundFreely catalog'?'selected music':'generated '+(tab==='music'?'audio':'video')}</a></p>{tab==='music'?<audio controls preload="metadata" src={mediaUrl(result.file)}/>:<video controls playsInline preload="metadata" src={apiUrl(result.file)} style={{width:'100%',maxHeight:420,borderRadius:12}}/>}</>}{result.note&&<p>{result.note}</p>}{result.credit&&<p><b>Required music credit:</b> {result.credit}</p>}</div>}
      <div className="provider"><span>MODEL CONNECTIONS</span><b className={(tab==='music'?health?.music:health?.video)?'connected':''}>{tab==='music'?(health?.music_provider||'Music model not configured'):(health?.video_provider||'Video model not configured')}</b></div>
    </section>:tab==='beats'?<section className="panel"><div className="panel-title"><div className="round"><Disc3/></div><div><h3>Quick beat pad</h3><p>Tap the pads to build a rhythm in your browser.</p></div></div><div className="tempo">TEMPO <strong>{tempo} BPM</strong><input type="range" min="60" max="180" value={tempo} onChange={e=>setTempo(+e.target.value)}/></div><div className="pads">{['Kick','Snare','Hi-hat','Clap','Tom','Crash','Rim','Shaker'].map((n,i)=><button key={n} onClick={e=>{e.currentTarget.classList.add('hit');setTimeout(()=>e.currentTarget.classList.remove('hit'),160)}}><span>{['🥁','🥁','🔔','👏','🪘','✨','🔊','🎵'][i]}</span>{n}</button>)}</div><p className="hint">Beat pad preview interface — connect sample audio assets to enable sound playback.</p></section>:<section className="panel"><div className="panel-title"><div className="round"><Library/></div><div><h3>My projects</h3><p>Your recent AI generation requests.</p></div></div>{history.length?history.map((h,i)=><div className="history" key={i}><span>{h.type==='music'?'♫':'▶'}</span><div><b>{h.prompt}</b><small>{h.type} · {h.date}</small>{h.file&&<a href={mediaUrl(h.file)} target="_blank" rel="noreferrer">Open file</a>}</div><code>{h.id}</code></div>):<div className="empty">Your creations will appear here after you generate music or video.</div>}</section>}
    <footer><span> D-ROCKIN&ROLLIN © 2026</span><span><Settings2 size={13}/> AI server status: {health?.music||health?.video?'model available':health?'models unavailable':'checking/offline'}</span></footer>
  </main>
}
createRoot(document.getElementById('root')).render(<App/>);
