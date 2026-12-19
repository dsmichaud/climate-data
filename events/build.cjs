// One little-endian column per variable. Hundredths, INT32_MIN means unavailable.
// Input is the same QC'd local clock grid as the Hourly Climate product.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
module.exports=function build(dir,g,{rhFromTTd,heatIndexF,windChillF}){
 const folder=path.join(dir,'events-v2');fs.mkdirSync(folder,{recursive:true});
 function save(key,values){
  // Keep daily columns whole. Split hourly fields into five-year blocks.
  // An offset and the greatest common divisor pack hundredths losslessly.
  const hourly=values.length===g.nH;
  const gcd=(x,y)=>y?gcd(y,x%y):x;
  for(let year=1991;year<=g.y1;year+=5){
   const slot=y=>(Date.UTC(y,0,1)/86400000-g.t0)*24;
   const start=hourly?slot(year):0,end=hourly?Math.min(slot(year+5),g.nH):values.length;
   const nums=new Int32Array(end-start);
   let lo=Infinity,hi=-Infinity,unit=0;
   for(let i=start;i<end;i++){
    const x=values[i];
    if(!Number.isFinite(x)){nums[i-start]=-2147483648;continue}
    const n=Math.round(x*100);
    nums[i-start]=n;
    lo=Math.min(lo,n);hi=Math.max(hi,n);
    unit=gcd(unit,Math.abs(n))
   }
   if(!Number.isFinite(lo))lo=hi=0;
   unit=unit||1;
   const range=(hi-lo)/unit,width=range<255?1:range<65535?2:4,empty=2**(8*width)-1;
   const buf=Buffer.alloc(13+width*nums.length);
   buf.writeInt32LE(lo);buf.writeUInt32LE(unit,4);buf.writeUInt32LE(nums.length,8);buf[12]=width;
   for(let i=0;i<nums.length;i++){
    const n=nums[i],v=n===-2147483648?empty:(n-lo)/unit;
    buf.writeUIntLE(v,13+i*width,width)
   }
   const file=key+(hourly?'-'+year:'')+'.gzdata';
   fs.writeFileSync(path.join(folder,file),z.gzipSync(buf,{level:7}));
   if(!hourly)break
  }
 }
 const map=f=>Float64Array.from(g.T,(t,i)=>f(t,i));
 for(let key of ['T','Td','W','G','D','V','C','SLP','P'])save(key,g[key]);
 save('RH',map((t,i)=>Math.min(100,rhFromTTd(t,g.Td[i]))));
 save('HI',map((t,i)=>heatIndexF(t,g.Td[i])));
 save('WC',map((t,i)=>windChillF(t,g.W[i])));
 save('wind',map((t,i)=>Number.isFinite(g.W[i])?Math.max(g.W[i],Number.isFinite(g.G[i])?g.G[i]:0):g.G[i]));
 const codes=[/RA|DZ/,/SN|SG/,/FG/,/TS/,/FZRA|FZDZ/,/BLSN/,/PL/,/SN|SG|BLSN/];
 save('wx',map((t,i)=>{
  if(!g.routinePresent[i])return NaN;
  const s=(g.wxs[i]||'').replace(/VC\w+/g,'');
  return codes.reduce((n,re,k)=>n+(re.test(k===1?s.replace(/(BL|DR)SN/g,''):s)?2**k:0),0)
 }));
 const daily={};
 for(const key of ['high','low','precip','snow','depth','maxwind','minvis','hours'])daily[key]=new Float64Array(g.nDays).fill(NaN);
 for(let d=0;d<g.nDays;d++){
  let n=0,w=[],v=[];
  for(let h=d*24;h<d*24+24;h++){
   n+=g.routinePresent[h];
   if(Number.isFinite(g.W[h]))w.push(g.W[h]);
   if(Number.isFinite(g.G[h]))w.push(g.G[h]);
   if(Number.isFinite(g.V[h]))v.push(g.V[h])
  }
  daily.hours[d]=n;
  if(w.length)daily.maxwind[d]=Math.max(...w);
  if(v.length)daily.minvis[d]=Math.min(...v)
 }
 const p=path.join(dir,'daily.csv');
 if(fs.existsSync(p)||fs.existsSync(p+'.gz')){
  const lines=(fs.existsSync(p)?fs.readFileSync(p):z.gunzipSync(fs.readFileSync(p+'.gz'))).toString().split(/\r?\n/).filter(x=>x&&!x.startsWith('#'));
  const keys=(lines.shift()||'').trim().split(',');
  const fields={high:'max_temp_f',low:'min_temp_f',precip:'precip_in',snow:'snow_in',depth:'snowd_in'};
  for(const line of lines){
   const row=line.split(','),d=Date.parse(row[keys.indexOf('day')])/86400000-g.t0;
   if(!Number.isInteger(d)||d<0||d>=g.nDays)continue;
   for(const [k,col] of Object.entries(fields)){
    const raw=row[keys.indexOf(col)]?.trim(),x=raw==='T'?0:Number(raw);
    if(!raw||!Number.isFinite(x))continue;
    if(k==='high'||k==='low'?x>-90&&x<140:x>=0&&x<({precip:30,snow:60,depth:300})[k])daily[k][d]=x
   }
   if(daily.high[d]<daily.low[d])daily.high[d]=daily.low[d]=NaN
  }
 }
 for(const [k,v] of Object.entries(daily))save(k,v)
 // Clean only obsolete generated columns restored from the Pages build cache.
 const legacy=path.join(dir,'events-v1');
 if(fs.existsSync(legacy))for(const f of fs.readdirSync(legacy)){
  if(/^[A-Za-z]+\.gzdata$/.test(f))fs.unlinkSync(path.join(legacy,f))
 }
}
