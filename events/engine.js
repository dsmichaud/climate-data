'use strict';
const hourly={T:'Temperature °F',Td:'Dew point °F',RH:'Humidity %',W:'Wind mph',G:'Gust mph',wind:'Wind or gust mph',D:'Wind direction °',V:'Visibility mi',SLP:'Sea level mb',P:'Hourly precip in',HI:'Heat index °F',WC:'Wind chill °F',C:'Sky cover',wx:'Weather code'};
const daily={high:'Daily high °F',low:'Daily low °F',precip:'Daily precip in',snow:'Snowfall in',depth:'Snow depth in',maxwind:'Peak wind or gust mph',minvis:'Minimum visibility mi',hours:'Hours reporting'};
const categories={wx:['Rain or drizzle','Falling snow','Fog','Thunder','Freezing rain or drizzle','Blowing snow','Ice pellets','Snow or blowing snow'],C:['Clear','Few','Scattered','Broken','Overcast / VV']};
const operators={ge:'≥',gt:'>',le:'≤',lt:'<',eq:'='};
const epoch=Date.UTC(1991,0,1),dayMs=86400000,missing=-2147483648;
function compare(a,op,b){switch(op){case 'ge':return a>=b;case 'gt':return a>b;case 'le':return a<=b;case 'lt':return a<b;case 'eq':return a===b}}
function search(q,data){
 const step=q.mode==='hour'?24:1,from=(Date.parse(q.from)-epoch)/dayMs,to=(Date.parse(q.to)-epoch)/dayMs;
 const tests=q.rules.map(([key,op,num])=>({key,op,cut:Math.round(num*100),day:Object.hasOwn(daily,key),a:data[key]}));
 const list=[],all=q.join==='all',extreme=/^l/.test(tests[0].op)?Math.min:Math.max;
 let begin=-1,first=null,at=-1,eligible=0,known=0,hits=0,byYear={},valid=tests.map(()=>0);
 function finish(end){
  if(begin>=0&&end-begin>=q.duration){
   list.push([begin,end-1,first===null?null:first/100,at]);
   const y=new Date(epoch+Math.floor(begin/step)*dayMs).getUTCFullYear();
   byYear[y]=(byYear[y]||0)+1;hits+=end-begin
  }
  begin=-1;first=null;at=-1
 }
 for(let d=from;d<=to;d++){
  const m=new Date(epoch+d*dayMs).getUTCMonth()+1;
  if(!q.months.includes(m)){finish(d*step);continue}
  for(let h=0;h<step;h++){
   const i=d*step+h;
   if(step===24&&!(q.h0<=q.h1?h>=q.h0&&h<=q.h1:h>=q.h0||h<=q.h1)){finish(i);continue}
   eligible++;
   if(step===24&&data.wx?.[i]===missing){finish(i);continue}
   let ok=all,have=0,x0=null;
   for(let k=0;k<tests.length;k++){
    const {a,key,op,cut,day}=tests[k],x=a[day?d:i];
    if(x===missing||x===undefined){if(all)ok=false;continue}
    have++;valid[k]++;
    const pass=key==='wx'?!!((x/100)&(1<<(cut/100))):compare(x,op,cut);
    if(k===0&&pass)x0=key==='wx'?cut:x;
    if(all&&!pass)ok=false;
    if(!all&&pass)ok=true
   }
   if(have===tests.length)known++;
   if(!ok){finish(i);continue}
   if(begin<0)begin=i;
   if(x0!==null&&(first===null||extreme(first,x0)!==first)){first=x0;at=i}
  }
 }
 finish((to+1)*step);
 return {list,eligible,known,valid,byYear,hits}
}
if(typeof module!=='undefined')module.exports={search,missing};
if(typeof importScripts==='function'){
 let cache=new Map(),latest=0,active;
 function read(id,key,n){
  const path='../data/'+id+'/events-v1/'+key+'.gzdata';
  if(!cache.has(path)){
   if(cache.size>=14)cache.delete(cache.keys().next().value);
   cache.set(path,fetch(path).then(async r=>{
    if(!r.ok)throw Error('Column unavailable');
    const buffer=await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer();
    if(buffer.byteLength!==4*n)throw Error('Archive version mismatch');
    return new Int32Array(buffer)
   }).catch(e=>{cache.delete(path);throw e}))
  }
  return cache.get(path)
 }
 onmessage=async({data:q})=>{
  if(q.inspect){
   if(!active||active.q.serial!==q.serial)return;
   const {data,step}=active,rows=[];
   for(let i=q.begin;i<=Math.min(q.end,q.begin+99);i++){
    rows.push([i,...active.q.rules.map(([key])=>{
     const x=data[key][Object.hasOwn(daily,key)?Math.floor(i/step):i];
     return x===missing?null:x/100
    })])
   }
   postMessage({inspect:true,serial:q.serial,rows,begin:q.begin});return
  }
  latest=q.serial;
  try{
   const n=(Date.UTC(q.last+1,0,1)-epoch)/dayMs,data={};
   const keys=new Set(q.rules.map(r=>r[0]));
   // A daily OR condition must never invent an hour without a routine report.
   if(q.mode==='hour'&&q.join==='any'&&q.rules.some(r=>Object.hasOwn(daily,r[0])))keys.add('wx');
   await Promise.all([...keys].map(async key=>{data[key]=await read(q.station,key,n*(Object.hasOwn(daily,key)?1:24))}));
   if(latest!==q.serial)return;
   active={data,q,step:q.mode==='hour'?24:1};
   postMessage({serial:q.serial,...search(q,data)})
  }catch(e){postMessage({serial:q.serial,error:String(e)})}
 }
}
