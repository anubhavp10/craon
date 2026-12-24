'use client'
import {useState, useRef, useEffect} from 'react'
import {ArrowUp, Plus, X, FileAudio, Film, Check, Paperclip, PanelLeft, History, SquarePen, ShieldCheck, AudioLines, Images, MessageCircle, ScanLine, LoaderCircle, HardDrive} from 'lucide-react'

type Media = {id:string, name:string, type:string, size:number}
type Turn = {id:string, ids:string[], thread:string, question:string, answer:string, citations:{id:string,second:number|null}[]}
const clock = (s:number) => [Math.floor(s/60), Math.floor(s%60)].map(x=>String(x).padStart(2,'0')).join(':')
const src = (f:Media) => '/api/media/' + f.id

async function api(path:string, body?:FormData|object){
  const res = await fetch('/api/'+path, body instanceof FormData ? {method:'POST',body} :
    body ? {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)} : {cache:'no-store'})
  if (!res.ok) {
    const error = await res.json().catch(()=>({}))
    throw Error(typeof error.detail === 'string' ? error.detail : 'Request failed. Check your selection and try again.')
  }
  return res.json()
}

function Ribbon(){
  return <svg className="ribbon" viewBox="0 0 1100 240" aria-hidden preserveAspectRatio="none">
    <defs><linearGradient id="silk">
      {['#9af0ff','#5192ff','#653aff','#9b55ff','#fa76bc','#ffae89'].map((color,i)=>
        <stop key={color} offset={i/5} stopColor={color}/>)}
    </linearGradient></defs>
    {Array.from({length:92},(_,i)=>{
      const t=i/91
      const d=['M -10 '+(150-80*t),
        'C 165 '+(128+180*t)+' 218 '+(-32+245*t)+' 388 '+(103+40*t),
        'S 602 '+(238-302*t)+' 746 '+(130-72*t),
        'S 970 '+(5+260*t)+' 1110 '+(111-52*t)].join(' ')
      return <path key={i} d={d} fill="none" stroke="url(#silk)" strokeWidth="1.15" opacity=".65"/>
    })}
  </svg>
}

export default function Workspace(){
  const [files,setFiles]=useState<Media[]>([])
  const [ids,setIds]=useState<string[]>([])
  const [turns,setTurns]=useState<Turn[]>([])
  const [thread,setThread]=useState('default')
  const [model,setModel]=useState('')
  const [cloud,setCloud]=useState(false)
  const [vision,setVision]=useState(false)
  const [provider,setProvider]=useState('')
  const [draftKey,setDraftKey]=useState('')
  const [apiKey,setApiKey]=useState('')
  const [offline,setOffline]=useState(false)
  const remote=!offline && (cloud || !!apiKey)
  const available=vision || remote
  const [busy,setBusy]=useState('')
  const [error,setError]=useState('')
  const [query,setQuery]=useState('')
  const [preview,setPreview]=useState<{file:Media,time:number}|null>(null)
  const [consent,setConsent]=useState(false)
  const [setup,setSetup]=useState(false)
  const [rail,setRail]=useState(false)
  const [history,setHistory]=useState(false)
  const input=useRef<HTMLInputElement>(null)
  const end=useRef<HTMLDivElement>(null)
  const chat=turns.filter(t=>t.thread===thread)
  const selected=files.filter(f=>ids.includes(f.id))

  useEffect(()=>{
    api('library').then(data=>{
      setFiles(data.files)
      setTurns(data.turns)
      setModel(data.model)
      setCloud(data.cloud)
      setProvider(data.provider)
      setVision(data.vision)
      setThread(data.turns.at(-1)?.thread || 'default')
      setIds(data.turns.at(-1)?.ids || data.files.slice(0,5).map((f:Media)=>f.id))
    }).catch(()=>setError('API unavailable. Start FastAPI and reload the page.'))
  },[])
  useEffect(()=>{end.current?.scrollIntoView()},[turns,thread,busy])
  useEffect(()=>{
    function escape(e:KeyboardEvent){
      if(e.key==='Escape'){setPreview(null);setConsent(false);setSetup(false);setRail(false)}
    }
    window.addEventListener('keydown',escape)
    return ()=>window.removeEventListener('keydown',escape)
  },[])

  async function add(list:File[]){
    if(busy || !list.length)return
    setError('')
    setBusy('Importing media')
    const imported:Media[]=[]
    const errors:string[]=[]
    for(const file of list.slice(0,5)){
      try{
        const data=new FormData()
        data.append('file',file)
        imported.push(await api('media',data))
      }catch(e){errors.push(file.name+' · '+(e as Error).message)}
    }
    if(list.length>5)errors.push('Only the first five files were processed.')
    setFiles(prev=>Array.from(new Map([...prev,...imported].map(f=>[f.id,f])).values()))
    if(imported.length)setIds(prev=>Array.from(new Set([...imported.map(f=>f.id),...prev])).slice(0,5))
    setError(errors.join(' '))
    setBusy('')
    setRail(false)
  }

  async function ask(approved=false){
    if(busy || !query.trim())return
    if(!ids.length){input.current?.click();return}
    if(remote && !approved){setConsent(true);return}
    if(!available && !/\b(colou?rs?|hues?|shades?|palette)\b/i.test(query)){setSetup(true);return}
    setConsent(false)
    setBusy(remote?'Reviewing selected media with Gemini':'Inspecting frames locally. The first answer can take a few minutes')
    setError('')
    try{
      const turn=await api('ask',{thread,ids,question:query.trim(),approved,use_local:!remote,api_key:remote&&apiKey?apiKey:undefined,request_id:crypto.randomUUID()})
      setTurns(prev=>[...prev,turn])
      setQuery('')
    }catch(e){setError((e as Error).message)}
    finally{setBusy('')}
  }

  const prompts = remote ? ['Summarize the key moments','Compare these files','What was said?'] :
    vision ? ['Summarize the action','Compare these files','What happens near the end?'] :
    ['Describe the colors','Compare colors','When do colors change?']
  return <main onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();if(!consent&&!preview)add(Array.from(e.dataTransfer.files))}}>
    <input hidden type="file" multiple accept="image/jpeg,image/png,image/webp,audio/*,video/*,.mkv,.mov,.avi,.m4v" ref={input}
      onChange={e=>{add(Array.from(e.target.files||[]));e.target.value=''}}/>
    {rail&&<button className="shade" aria-label="Close library" onClick={()=>setRail(false)}/>}
    <aside className={rail?'open':''}>
      <div className="brand"><span className="logo">{[0,1,2,3].map(i=><i key={i}/>)}</span>Spool
      <button className="mobile" onClick={()=>setRail(false)} aria-label="Close"><X/></button></div>
      <button className="primary" disabled={!!busy} onClick={()=>{setThread(crypto.randomUUID());setQuery('');setHistory(false);setRail(false);setError('')}}><SquarePen/>New chat</button>
      <nav><button className={!history?'active':''} onClick={()=>setHistory(false)}><Images/>Library <small>{files.length}</small></button>
      <button className={history?'active':''} onClick={()=>setHistory(true)}><History/>History</button></nav>
      <div className="stack">
      {history ? turns.filter((t,i)=>turns.findIndex(x=>x.thread===t.thread)===i).reverse().map(t=>
        <button className="item" key={t.id} onClick={()=>{setThread(t.thread);setIds([...turns].reverse().find(x=>x.thread===t.thread)!.ids);setRail(false)}}><MessageCircle/><span>{t.question}</span></button>) :
      files.map(f=><div className="item" key={f.id}>
        <button className="file" onClick={()=>setPreview({file:f,time:0})}>
          {f.type.startsWith('image')?<img alt="" src={src(f)}/>:f.type.startsWith('audio')?<FileAudio/>:<Film/>}
          <span>{f.name}<small>{Math.max(1,Math.round(f.size/1024))} KB</small></span>
        </button>
        <button aria-label={'Select '+f.name} aria-pressed={ids.includes(f.id)} disabled={!!busy} className="check" onClick={()=>{
          if(ids.includes(f.id))setIds(ids.filter(id=>id!==f.id))
          else if(ids.length<5)setIds([...ids,f.id])
          else setError('Select up to five sources.')
        }}>{ids.includes(f.id)&&<Check size={13}/>}</button>
      </div>)}
      {!history&&<button className="import" disabled={!!busy} onClick={()=>input.current?.click()}><Plus/>Add media</button>}
      {history&&!turns.length&&<p>Your questions will appear here.</p>}
      </div>
      <footer><HardDrive/><div>Local library<small>Saved on this device</small></div></footer>
    </aside>
    <section>
      <header><button className="mobile" aria-label="Library" onClick={()=>setRail(true)}><PanelLeft/></button>
        <strong>Workspace</strong><span className="slash">/</span><span>{chat.length?'Conversation':'New chat'}</span>
        <button className="mode" disabled={!!busy} aria-label="Model settings" onClick={()=>setSetup(true)}><i/>{model ? (remote ? provider : vision ? 'Qwen · Local' : 'Colors only') : 'Connecting'}</button>
      </header>
      <div className={'work '+(chat.length?'talk':'')}>
        {!chat.length?<div className="intro">
          <Ribbon/>
          <h1>Ask your media</h1>
          <p>{remote?'Explore images, video and audio with clickable sources.':vision?'Find moments in your videos and compare images on this device.':'Explore colors across images and video, right on your device.'}</p>
        </div>:<div className="transcript">
          {chat.map(turn=><article key={turn.id}><div className="question">{turn.question}</div>
            <div className="by"><AudioLines/>Spool</div>{turn.answer}
            <div className="references">{turn.citations.map((ref,i)=>{
              const file=files.find(f=>f.id===ref.id)
              return file&&<button key={i} onClick={()=>setPreview({file,time:ref.second??0})}><ScanLine/>{file.name} {ref.second!==null&&clock(ref.second)}</button>
            })}</div>
          </article>)}<div ref={end}/>
        </div>}
        <div className="compose">
          {error&&<div role="alert">{error}<button aria-label="Dismiss" onClick={()=>setError('')}><X/></button></div>}
          <div className="box">
            <textarea aria-label="Ask a question" maxLength={1500} disabled={!!busy} value={query} placeholder={available ? 'Ask about the selected files...' : 'Ask about colors or when they change...'}
              onChange={e=>setQuery(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();ask()}}}/>
            <div className="tools">
              <button className="attach" disabled={!!busy} onClick={()=>input.current?.click()}><Paperclip/>{ids.length?ids.length+' selected':'Attach media'}</button>
              <button className="send" aria-label="Send question" disabled={!!busy||!query.trim()} onClick={()=>ask()}>{busy?<LoaderCircle className="spin"/>:<ArrowUp/>}</button>
            </div>
          </div>
          {busy?<p role="status">{busy}…</p>:!chat.length&&<div className="prompts">{prompts.map((p,i)=><button key={p} onClick={()=>setQuery(p)}>
            {i===0?<ScanLine/>:i===1?<Images/>:<AudioLines/>}{p}</button>)}</div>}
        </div>
      </div>
      <div className="note"><ShieldCheck/>{remote?'Review each cloud request before sending':vision?'Sampled video frames · Connect Gemini for audio and speech':'Local color analysis'}<button disabled={!!busy} onClick={()=>setSetup(true)}>Model settings</button></div>
      {setup&&<div className="overlay"><div role="dialog" aria-modal className="dialog">
        <div className="bar"><h2>Model settings</h2><button aria-label="Close settings" onClick={()=>{setSetup(false);setDraftKey('')}}><X/></button></div>
        <p>{vision?'Local vision analyzes sampled frames. It can miss brief events and cannot hear audio.':'Local color analysis is available. Refresh after the vision service starts.'}</p>
        <button className="attach" onClick={()=>{setApiKey('');setDraftKey('');setOffline(true);setSetup(false)}}>Use local mode</button>
        <h3>Gemini · Video and speech</h3>
        <p>Each request needs your approval. Google processes the selected files and chat context. API usage may incur charges.</p>
        {!cloud&&<><label htmlFor="token">Gemini API key</label>
          <input className="secret" id="token" type="password" autoComplete="off" maxLength={256} value={draftKey} onChange={e=>setDraftKey(e.target.value)} placeholder={apiKey?'Key connected for this tab':'Paste your key here'}/>
          <p>The key stays in memory for this tab. Refresh to clear it.</p></>}
        <div className="bar"><a href="https://aistudio.google.com/apikey" target="_blank" rel="noreferrer">Get a Gemini key</a>
        <button className="primary" disabled={!cloud&&!draftKey.trim()&&!apiKey} onClick={()=>{setApiKey(draftKey.trim()||apiKey);setDraftKey('');setOffline(false);setSetup(false)}}>Use Gemini</button></div>
      </div></div>}
    </section>
    {preview&&<div className="overlay" onClick={()=>setPreview(null)}><div role="dialog" aria-modal className="viewer" onClick={e=>e.stopPropagation()}>
      <div className="bar">{preview.file.name}<button aria-label="Close" onClick={()=>setPreview(null)}><X/></button></div>
      {preview.file.type.startsWith('image')?<img src={src(preview.file)} alt={preview.file.name}/>:
      preview.file.type.startsWith('video')?<video controls src={src(preview.file)} onLoadedMetadata={e=>e.currentTarget.currentTime=preview.time}/>:
      <audio controls src={src(preview.file)} onLoadedMetadata={e=>e.currentTarget.currentTime=preview.time}/>}
    </div></div>}
    {consent&&<div className="overlay"><div role="dialog" aria-modal className="dialog">
      <h2>Ask Gemini?</h2><p>This sends the selected files, question and up to four previous turns for this selection to Google for analysis.</p>
      {selected.map(f=><div key={f.id}>{f.name}</div>)}
      <div className="bar"><button onClick={()=>setConsent(false)}>Cancel</button><button className="primary" onClick={()=>ask(true)}>Allow once</button></div>
    </div></div>}
  </main>
}
