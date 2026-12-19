// One little-endian column per variable. Hundredths, INT32_MIN means unavailable.
// Input is the same QC'd local clock grid as the Hourly Climate product.
const fs=require('node:fs'),path=require('node:path'),z=require('node:zlib');
module.exports=function build(dir,g,{rhFromTTd,heatIndexF,windChillF}){
 const folder=path.join(dir,'events-v1');fs.mkdirSync(folder,{recursive:true});
 function save(key,values){
  const buf=Buffer.alloc(values.length*4);
  for(let i=0;i<values.length;i++){
   const v=values[i];
   buf.writeInt32LE(Number.isFinite(v)?Math.round(v*100):-2147483648,i*4)
  }
  fs.writeFileSync(path.join(folder,key+'.gzdata'),z.gzipSync(buf,{level:4}))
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
}
