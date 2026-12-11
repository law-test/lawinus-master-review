import {sheetCount} from './edition';
import React,{createContext,useContext,useEffect,useLayoutEffect,useRef,useState} from 'react';
import {ReaderError,type Session} from './reader-api';
import {pageCache} from './visible-page-cache';
import separators from './data/line-separators.json';
import sectionData from './data/section-link-data.json';
import sourceSpanData from './data/citation-source-spans.json';
import bibliographyData from './data/bibliography-spans.json';
import {sectionHref} from './section-navigation';

export type Rect={x:number;y:number;w:number;h:number};
export type TextLine=Rect&{text:string;size?:number;index?:number};
// note: 본문 인용(저자·연도) / source: 참고문헌 목록의 항목 / section: 목차에서 본문으로 / external: 바깥 주소
export type PageTarget=Rect&{kind:'note'|'cross'|'external'|'section'|'source';number?:number;targetPage?:number;targetY?:number;noteNumber?:number;noteStart?:number;noteEnd?:number;sourceId?:string;sourcePage?:number;sourceGroup?:string;rects?:Rect[];line?:number;title?:string;label?:string;cite?:string;url?:string;start?:number;end?:number};
const sectionTargets=sectionData as unknown as Record<string,PageTarget[]>;
type SourceSpan={number:number;id:string;sourceId?:string;sourcePage?:number;label:string;cite?:string;noteStart:number;noteEnd:number;rects:(Rect&{line:number})[]};
const sourceSpans=sourceSpanData as unknown as Record<string,SourceSpan[]>;
const bibliographySpans=bibliographyData as unknown as Record<string,SourceSpan[]>;
// 이 좌표들은 열람 앱과 함께 배포된다. 쪽이 화면에 오르는 즉시 쓸 수 있다.
const bundledPages=new Map<number,PageMetadata>();
function bundledPage(page:number):PageMetadata{
  const found=bundledPages.get(page);
  if(found)return found;
  const data={lines:[],targets:[...sourceTargets(page),...entryTargets(page),...(sectionTargets[page]||[])].filter(box)};
  bundledPages.set(page,data);
  return data;
}
const firstSourcePage=new Map<string,number>();
for(const table of [sourceSpans,bibliographySpans])
  for(const [page,spans] of Object.entries(table))
    for(const s of spans)if(!firstSourcePage.has(s.id))firstSourcePage.set(s.id,Number(page));
function sourceTargets(page:number):PageTarget[]{
  return (sourceSpans[page]||[]).filter(s=>s.rects.length>0).map(s=>({
    ...s.rects[0],kind:'note',number:s.number,noteNumber:s.number,sourceGroup:s.id,
    sourceId:s.sourceId,sourcePage:s.sourcePage,noteStart:s.noteStart,noteEnd:s.noteEnd,
    title:s.label,label:s.label,cite:s.cite,rects:s.rects,
  }));
}
function entryTargets(page:number):PageTarget[]{
  return (bibliographySpans[page]||[]).filter(s=>s.rects.length>0).map(s=>({
    ...s.rects[0],kind:'source',sourceGroup:s.id,sourceId:s.sourceId,sourcePage:s.sourcePage,
    title:s.label,label:s.label,rects:s.rects,
  }));
}
// 두 쪽에 걸친 인용은 인용 문장과 선택 상자에서 하나로 다룬다.
const worksByNote=new Map<number,SourceSpan[]>();
for(const [sheet,spans] of Object.entries(sourceSpans)){
  for(const span of spans){
    if(firstSourcePage.get(span.id)!==Number(sheet))continue;
    const works=worksByNote.get(span.number)||[];
    works.push(span);
    worksByNote.set(span.number,works);
  }
}
export function worksInNote(number:number){return worksByNote.get(number)||[];}
type PageMetadata={lines:TextLine[];targets:PageTarget[];width?:number;height?:number};
export type InlineLink={start:number;end:number;target:PageTarget};

function box(r:Rect){return [r.x,r.y,r.w,r.h].every(Number.isFinite)&&r.w>0&&r.h>0&&r.x>=-.015&&r.y>=-.015&&r.x<1.02&&r.y<1.02;}
const openMetadata=pageCache<PageMetadata>(12,2*1024*1024,async response=>{
  const raw=(await response.json()) as PageMetadata;
  if(!Array.isArray(raw.lines))throw Error('쪽의 문자 정보를 확인하지 못했습니다.');
  return {...raw,lines:raw.lines.flatMap((line,index)=>typeof line.text==='string'&&box(line)?[{...line,index}]:[]),targets:(raw.targets||[]).filter(box)};
},data=>data.lines.reduce((bytes,line)=>bytes+line.text.length*2+80,0)+data.targets.length*128);

export function usePageMetadata(session:Session,query:string,active=true,textAllowed=false) {
  const [state,setState]=useState<{query:string;token:string;data?:PageMetadata;error?:string}>({query:'',token:''});
  const [attempt,setAttempt]=useState(0);
  const params=new URLSearchParams(query);
  const page=params.get('metadata')==='page'?Number(params.get('page')):0;
  const initial=active&&Number.isInteger(page)&&page>0&&page<=sheetCount?bundledPage(page):undefined;
  useEffect(()=>{
    if(!active||!textAllowed)return;
    let alive=true,timer=0;
    const targets:PageTarget[]=initial?.targets||[];
    const item=openMetadata(session,query);
    item.promise.then(data=>{if(alive)setState({query,token:session.token,data:{lines:data.lines,targets:page?targets:data.targets}});},e=>{
      if(!alive)return;
      if(e instanceof ReaderError&&e.status===429)timer=window.setTimeout(()=>setAttempt(v=>v+1),e.wait*1000);
      setState({query,token:session.token,data:{lines:[],targets},error:'글자를 불러오지 못했습니다.'});
    });
    return ()=>{alive=false;clearTimeout(timer);item.release();};
  },[session,query,page,initial,active,attempt,textAllowed]);
  const current=active&&state.token===session.token&&state.query===query?state:undefined;
  return {data:current?.data??initial,error:current?.error,retry:()=>setAttempt(v=>v+1)};
}

export function safeURL(raw?:string){
  if(!raw)return undefined;
  try{
    const link=new URL(raw);
    return link.protocol==='https:'&&!link.username&&!link.password?link.href:undefined;
  }catch{return undefined;}
}
export function targetLabel(t:PageTarget){return t.sourceGroup?t.title||t.cite||'인용 '+t.number:t.title||t.label||'원문 확인';}
function positioning(r:Rect){return {left:r.x*100+'%',top:r.y*100+'%',width:r.w*100+'%',height:r.h*100+'%'};}
const within=(p:{x:number;y:number},r:Rect)=>p.x>=r.x&&p.y>=r.y&&p.x<=r.x+r.w&&p.y<=r.y+r.h;

// 이웃한 두 쪽에 같은 인용의 앞뒤가 나뉘어 있을 수 있다.
const HighlightContext=createContext<{
  active?:string;point:(id?:string)=>void;focus:(id?:string)=>void;
}>({point:()=>{},focus:()=>{}});
export function SourceHighlightScope({children}:{children:React.ReactNode}){
  const [pointer,point]=useState<string>(),[keyboard,setKeyboard]=useState<string>();
  function focus(id?:string){
    if(id)point(undefined);
    setKeyboard(id);
  }
  return <HighlightContext.Provider value={{active:pointer??keyboard,point,focus}}>{children}</HighlightContext.Provider>;
}

export function copyManuscriptSelection(event:React.ClipboardEvent<HTMLElement>){
  const selection=window.getSelection();
  if(!selection||selection.isCollapsed||!selection.rangeCount)return;
  const range=selection.getRangeAt(0);
  if(!event.currentTarget.contains(range.commonAncestorContainer))return;
  const output:string[]=[];
  for(const span of event.currentTarget.querySelectorAll<HTMLElement>('.page-text-run')){
    if(!range.intersectsNode(span))continue;
    const clipped=document.createRange();clipped.selectNodeContents(span);
    if(range.compareBoundaryPoints(Range.START_TO_START,clipped)>0)clipped.setStart(range.startContainer,range.startOffset);
    if(range.compareBoundaryPoints(Range.END_TO_END,clipped)<0)clipped.setEnd(range.endContainer,range.endOffset);
    let value=clipped.toString();if(!value)continue;
    if(output.length){
      const join=span.dataset.joinBefore??'\n';
      if(join===' '||join===''){
        output[output.length-1]=output[output.length-1].trimEnd();
        value=value.trimStart();
      }
      output.push(join);
    }
    output.push(value);
  }
  if(!output.length)return;
  event.clipboardData.setData('text/plain',output.join(''));event.preventDefault();
}
export function PageLayer({session,query,active=true,label,onTarget,textAllowed=false}:{session:Session;query:string;active?:boolean;label:string;textAllowed?:boolean;onTarget?:(t:PageTarget)=>void}){
  const {data,error,retry}=usePageMetadata(session,query,active,textAllowed);
  const host=useRef<HTMLDivElement>(null);
  const start=useRef<{x:number;y:number;touch:boolean;dragged:boolean}|null>(null);
  const lastSource=useRef<string|undefined>(undefined);
  const hover=useRef<HTMLSpanElement>(null);
  const highlight=useContext(HighlightContext);
  const [size,setSize]=useState({w:0,h:0});
  useLayoutEffect(()=>{
    const node=host.current;if(!node)return;
    const update=()=>{const r=node.getBoundingClientRect();setSize(prev=>prev.w===r.width&&prev.h===r.height?prev:{w:r.width,h:r.height});};
    update();const observer=new ResizeObserver(update);observer.observe(node);return()=>observer.disconnect();
  },[active]);
  const targets=[...(data?.targets||[])].sort((a,b)=>a.y-b.y||a.x-b.x);
  const directTargets=targets.filter(t=>!t.sourceGroup).sort((a,b)=>a.w*a.h-b.w*b.h);
  const page=new URLSearchParams(query).get('page')||'';
  function activate(t:PageTarget){
    if(t.kind==='external'){
      const url=safeURL(t.url);if(url)window.open(url,'_blank','noopener,noreferrer');
      return;
    }
    onTarget?.(t);
  }
  function hit(e:React.MouseEvent):PageTarget|undefined{
    const r=host.current!.getBoundingClientRect();if(!r.width||!r.height)return;
    const p={x:(e.clientX-r.left)/r.width,y:(e.clientY-r.top)/r.height};
    const direct=directTargets.find(t=>within(p,t));
    if(direct)return direct;
    return targets.find(t=>t.sourceGroup&&t.rects?.some(r=>within(p,r)));
  }
  function point(e:React.PointerEvent){
    if(start.current&&Math.hypot(e.clientX-start.current.x,e.clientY-start.current.y)>4)start.current.dragged=true;
    const node=host.current!, t=hit(e);
    node.title=t?targetLabel(t):'';node.style.cursor=t?'pointer':data?.lines?.length?'text':'default';
    const group=t?.sourceGroup;
    highlight.point(group);
    if(hover.current){hover.current.hidden=!t||!!group;if(t&&!group)Object.assign(hover.current.style,positioning(t));}
  }
  const order=(separators as Record<string,string>)[page]||'';
  if(!active)return null;
  return <div ref={host} className={'page-text-layer'+(data?.lines?.length?' has-text':' links-only')} aria-label={label}
    onPointerMove={point} onPointerLeave={()=>{highlight.point(undefined);if(hover.current)hover.current.hidden=true;}}
    onPointerDown={e=>{start.current=e.button===0&&e.isPrimary?{x:e.clientX,y:e.clientY,touch:e.pointerType==='touch',dragged:false}:null;}}
    onPointerCancel={()=>{start.current=null;}}
    onClick={e=>{
      const press=start.current;start.current=null;
      if(!press||press.dragged||e.shiftKey||Math.hypot(e.clientX-press.x,e.clientY-press.y)>4)return;
      const t=hit(e);
      // 붙어 있는 두 인용을 잇달아 누르면 두 번 누르기로 전달될 수 있다.
      // 같은 인용을 거듭 누른 경우에는 글자 선택을 유지한다.
      const group=t?.sourceGroup;
      const switching=Boolean(group&&lastSource.current&&group!==lastSource.current);
      if(e.detail>1&&!switching)return;
      const selection=window.getSelection();
      if(selection&&!selection.isCollapsed&&(host.current?.contains(selection.anchorNode)||host.current?.contains(selection.focusNode))){
        if(e.detail<=1||!switching)return;
        selection.removeAllRanges();
      }
      lastSource.current=group;
      if(t)activate(t);
    }}>
    {data?.lines.map((line,i)=>{
      const sep=order[line.index??i];return <TextRun key={i} line={line} width={size.w} height={size.h} joinBefore={sep==='C'?'':sep==='S'?' ':'\n'}/>;
    })}
    <span ref={hover} className="page-target-hover" aria-hidden="true" hidden/>
    {onTarget&&targets.map((t,i)=>{
      if(t.sourceGroup)return <React.Fragment key={t.sourceGroup}>
        {t.rects?.map((r,j)=><span key={j} aria-hidden="true" data-source-group={t.sourceGroup}
          className={'page-source-part'+(t.kind==='note'?' is-citation':'')+(highlight.active===t.sourceGroup?' is-highlighted':'')} style={positioning(r)}/>)}
        <button type="button" className="page-link source-link" style={positioning(t)} data-source-group={t.sourceGroup}
          data-source-id={t.sourceId} data-note-number={t.number} title={targetLabel(t)}
          tabIndex={firstSourcePage.get(t.sourceGroup)===Number(page)?0:-1}
          aria-label={(t.kind==='note'?'인용 '+t.number+' · ':'참고문헌 · ')+targetLabel(t)+' 열기'} onFocus={()=>highlight.focus(t.sourceGroup)} onBlur={()=>highlight.focus(undefined)}
          onClick={e=>{e.stopPropagation();activate(t);}}/>
      </React.Fragment>;
      const url=t.kind==='external'?safeURL(t.url):undefined;const name=t.kind==='external'?'참고자료':t.kind==='section'?'논문 본문':'인용';
      const cls='page-link '+t.kind+'-link';const props={className:cls,style:positioning(t),title:targetLabel(t),'data-note-number':t.noteNumber,'aria-label':name+' 열기 · '+targetLabel(t)};
      if(t.kind==='section'&&t.targetPage&&t.targetY!==undefined)return <a key={i} {...props}
        data-target-page={t.targetPage} data-target-y={t.targetY} href={sectionHref(t.targetPage,t.targetY)}
        onClick={e=>{e.stopPropagation();if(!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&!e.altKey){e.preventDefault();activate(t);}}}/>;
      return url?<a key={i} {...props} href={url} target="_blank" rel="noopener noreferrer" onClick={e=>e.stopPropagation()}/>:
        (((t.kind==='note'||t.kind==='cross')&&t.number)?<button type="button" key={i} {...props} onClick={e=>{e.stopPropagation();activate(t);}}/>:null);
    })}
    {error&&<button type="button" className="text-error" onClick={e=>{e.stopPropagation();retry();}}>다시 불러오기</button>}
  </div>;
}
let canvas:CanvasRenderingContext2D|null=null;
const font='Arial,"Malgun Gothic",sans-serif';
function TextRun({line,width,height,joinBefore}:{line:TextLine;width:number;height:number;joinBefore:string}){
  const h=line.h*height;
  if(!canvas)canvas=document.createElement('canvas').getContext('2d');
  const fontSize=Math.max(.1,h*.90);if(canvas)canvas.font=fontSize+'px '+font;
  const measured=canvas?.measureText(line.text).width||1;
  return <span className="page-text-run" data-join-before={joinBefore} style={{left:line.x*100+'%',top:line.y*100+'%',height:h,fontSize,lineHeight:h+'px',fontFamily:font,transform:'scaleX('+line.w*width/measured+')'}}>{line.text}</span>;
}

export function NoteText({text,links,onTarget}:{text:string;links:InlineLink[];onTarget:(t:PageTarget)=>void}){
  let cursor=0;const parts:React.ReactNode[]=[];
  for(const link of [...links].sort((a,b)=>a.start-b.start)){
    if(link.start<cursor||link.end<=link.start||link.end>text.length)continue;
    parts.push(text.slice(cursor,link.start));
    const phrase=text.slice(link.start,link.end);
    parts.push(<button key={link.start} type="button" className="inline-note-link"
      data-source-group={link.target.sourceGroup} data-source-id={link.target.sourceId} onClick={()=>onTarget(link.target)}>{phrase}</button>);
    cursor=link.end;
  }
  parts.push(text.slice(cursor));return <>{parts}</>;
}

// 쪽 위의 사각형은 인쇄된 줄을 따르고, 옆 창의 인용 문장은 줄바꿈 없이 이어 쓴다.
export function inlineLinks(text:string,noteNumber:number,targets:PageTarget[]):InlineLink[]{
  const sources=new Map<string,InlineLink>();
  for(const t of targets){
    if(!t.sourceGroup||t.kind!=='note'||t.number!==noteNumber)continue;
    const {noteStart:start,noteEnd:end}=t;
    if(start!==undefined&&end!==undefined&&start>=0&&end>start&&end<=text.length)sources.set(t.sourceGroup,{start,end,target:t});
  }
  // 「Jarvis, 2006, 2009」처럼 한 표기가 두 문헌을 가리키면 먼저 나온 문헌으로 잇는다.
  const picked:InlineLink[]=[];
  for(const link of [...sources.values()].sort((a,b)=>a.start-b.start||a.end-b.end)){
    if(picked.some(other=>link.start<other.end&&other.start<link.end))continue;
    picked.push(link);
  }
  return picked;
}

export function useNoteLinks(note?:{number:number;page:number;text:string}){
  return React.useMemo(()=>{
    if(!note)return [];
    const works=worksInNote(note.number);
    const pages=[...new Set([note.page,...works.map(work=>firstSourcePage.get(work.id)||note.page)])];
    return inlineLinks(note.text,note.number,pages.flatMap(p=>bundledPage(p).targets));
  },[note]);
}
