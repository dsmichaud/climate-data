'use strict';
const hourly={T:'Temperature °F',Td:'Dew point °F',RH:'Humidity %',W:'Wind mph',G:'Gust mph',wind:'Wind or gust mph',D:'Wind direction °',V:'Visibility mi',SLP:'Sea level mb',P:'Hourly precip in',HI:'Heat index °F',WC:'Wind chill °F',C:'Sky cover',wx:'Weather code'};
const daily={high:'Daily high °F',low:'Daily low °F',precip:'Daily precip in',snow:'Snowfall in',depth:'Snow depth in',maxwind:'Peak wind or gust mph',minvis:'Minimum visibility mi',hours:'Hours reporting'};
const changes={};
for(const [base,title,unit] of [['T','Temperature','°F'],['Td','Dew point','°F'],['SLP','Pressure','mb']]){
 for(const hours of [1,3,6,12,24]){
  const k=base+'delta'+hours;
  hourly[k]=title+' change · '+hours+'h '+unit;
  changes[k]={base,hours}
 }
}
hourly.previousT='Previous hour °F';
changes.previousT={base:'T',hours:1,previous:true};
daily.range='High minus low °F';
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
function unpack(buffer,n){
 const v=new DataView(buffer),lo=v.getInt32(0,true),unit=v.getUint32(4,true),width=v.getUint8(12);
 if(![1,2,4].includes(width)||!unit||v.getUint32(8,true)!==n||buffer.byteLength!==13+n*width)throw Error('Archive version mismatch');
 const out=new Int32Array(n),empty=2**(width*8)-1;
 for(let i=0;i<n;i++){
  const j=13+i*width,x=width===1?v.getUint8(j):width===2?v.getUint16(j,true):v.getUint32(j,true);
  out[i]=x===empty?missing:lo+x*unit
 }
 return out
}
function derive(key,data){
 const spec=changes[key],a=spec?data[spec.base]:data.high;
 const out=new Int32Array(a.length).fill(missing);
 if(spec){
  let run=0;
  for(let i=0;i<a.length;i++){
   run=a[i]===missing?0:run+1;
   if(run>spec.hours)out[i]=spec.previous?a[i-1]:a[i]-a[i-spec.hours]
  }
 }else if(key==='range'){
  for(let i=0;i<a.length;i++)if(a[i]!==missing&&data.low[i]!==missing)out[i]=a[i]-data.low[i]
 }
 return out
}
const offset=year=>(Date.UTC(year,0,1)-epoch)/dayMs;
function parts(q,key){
 if(Object.hasOwn(daily,key))return [[key,0,offset(q.last+1)]];
 const lookback=Math.max(0,...q.rules.map(([k])=>changes[k]?.base===key?changes[k].hours:0));
 const start=(Date.parse(q.from)-epoch)/dayMs*24-lookback,end=((Date.parse(q.to)-epoch)/dayMs+1)*24;
 const chunks=[];
 for(let y=1991;y<=q.last;y+=5){
  const a=offset(y)*24,b=offset(Math.min(y+5,q.last+1))*24;
  if(a<end&&b>start)chunks.push([key+'-'+y,a,b-a])
 }
 return chunks
}
if(typeof module!=='undefined')module.exports={search,missing,unpack,derive,parts};
if(typeof importScripts==='function'){
 const cache=new Map();
 let latest=0,active;
 function read(id,key,n){
  const path='../data/'+id+'/events-v2/'+key+'.gzdata';
  if(!cache.has(path)){
   if(cache.size>=50)cache.delete(cache.keys().next().value);
   cache.set(path,fetch(path).then(async r=>{
    if(!r.ok)throw Error('Column unavailable');
    return unpack(await new Response(r.body.pipeThrough(new DecompressionStream('gzip'))).arrayBuffer(),n)
   }).catch(e=>{cache.delete(path);throw e}))
  }
  return cache.get(path)
 }
 async function evaluate(q){
  const n=offset(q.last+1),data={},keys=new Set();
  for(const [k] of q.rules){
   if(k==='range'){keys.add('high');keys.add('low')}
   else keys.add(changes[k]?.base||k)
  }
  if(q.mode==='hour'&&q.join==='any'&&q.rules.some(r=>Object.hasOwn(daily,r[0])))keys.add('wx');
  const jobs=[];
  for(const key of keys){
   data[key]=new Int32Array(n*(Object.hasOwn(daily,key)?1:24)).fill(missing);
   for(const [name,start,size] of parts(q,key))jobs.push(async()=>data[key].set(await read(q.station,name,size),start))
  }
  await Promise.all(Array.from({length:6},async()=>{while(jobs.length&&latest===q.serial)await jobs.shift()()}));
  if(latest!==q.serial)return;
  for(const [k] of q.rules)if(!data[k])data[k]=derive(k,data);
  return {data,result:search(q,data)}
 }
 onmessage=async({data:q})=>{
  if(q.inspect){
   if(!active||active.q.serial!==q.serial)return;
   const {data,step}=active,rows=[];
   const keys=[...new Set(active.q.rules.flatMap(([k])=>k==='range'?['high','low',k]:changes[k]?[changes[k].base,k]:[k]))];
   for(let i=q.begin;i<=Math.min(q.end,q.begin+99);i++){
    rows.push([i,...keys.map(key=>{
     const x=data[key][Object.hasOwn(daily,key)?Math.floor(i/step):i];
     return x===missing?null:x/100
    })])
   }
   postMessage({inspect:true,keys,serial:q.serial,rows,begin:q.begin});return
  }
  latest=q.serial;
  for(const station of [q.station,...(q.compare||[])]){
   try{
    const r=await evaluate({...q,station});
    if(!r||latest!==q.serial)return;
    const {result,data}=r;
    if(station===q.station){
     active={data,q,step:q.mode==='hour'?24:1};
     postMessage({serial:q.serial,...result})
    }else{
     const {list,eligible,known,hits}=result;
     postMessage({serial:q.serial,comparison:station,count:list.length,eligible,known,hits})
    }
   }catch(e){
    if(latest!==q.serial)return;
    if(station===q.station){postMessage({serial:q.serial,error:String(e)});return}
    postMessage({serial:q.serial,comparison:station,error:true})
   }
  }
 }
}
