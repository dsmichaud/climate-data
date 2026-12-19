// Station Climate 6caca8c. Same local-time grid, validation and QC as the full station report.
  const CUM = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334, 365];
  const doyOf = (m0, dom) => (m0 === 1 && dom === 29 ? 58 : CUM[m0] + dom - 1);
  const nanArr = (n) => { const a = new Float32Array(n); a.fill(NaN); return a; };
  function quantileSorted(s, q) {
    const n = s.length; if (!n) return NaN;
    const pos = (n - 1) * q, lo = Math.floor(pos), hi = Math.ceil(pos);
    return s[lo] + (s[hi] - s[lo]) * (pos - lo);
  }
  function rhFromTTd(tF, tdF) {
    const t = (tF - 32) / 1.8, td = (tdF - 32) / 1.8, a = 17.625, b = 243.04;
    return 100 * Math.exp((a * td) / (b + td) - (a * t) / (b + t));
  }
  function heatIndexF(tF, tdF) {
    if (!(tF >= 80) || isNaN(tdF)) return NaN;
    const R = rhFromTTd(tF, tdF), T = tF;
    let hi = 0.5 * (T + 61 + (T - 68) * 1.2 + R * 0.094);
    if (hi >= 80) {
      hi = -42.379 + 2.04901523 * T + 10.14333127 * R - 0.22475541 * T * R - 0.00683783 * T * T - 0.05481717 * R * R
        + 0.00122874 * T * T * R + 0.00085282 * T * R * R - 0.00000199 * T * T * R * R;
      if (R < 13 && T <= 112) hi -= ((13 - R) / 4) * Math.sqrt((17 - Math.abs(T - 95)) / 17);
      else if (R > 85 && T <= 87) hi += ((R - 85) / 10) * ((87 - T) / 5);
    }
    return hi;
  }
  /** NWS wind chill (°F); defined only at 50 °F or colder with wind above 3 mph, NaN otherwise. */
  function windChillF(tF, mph) {
    if (!(tF <= 50) || !(mph > 3)) return NaN;
    const v = Math.pow(mph, 0.16);
    return 35.74 + 0.6215 * tF - 35.75 * v + 0.4275 * tF * v;
  }
  function createGrid(y0, y1, extraDays = 0) {
    const t0 = Math.round(Date.UTC(y0, 0, 1) / 864e5), nDays = Math.round(Date.UTC(y1 + 1, 0, 1) / 864e5) - t0 + extraDays, nH = nDays * 24;
    const g = {
      y0, y1, t0, nDays, nH,
      T: nanArr(nH), Td: nanArr(nH), W: nanArr(nH), D: nanArr(nH), G: nanArr(nH), P: nanArr(nH), C: nanArr(nH), ceil: nanArr(nH),
      A: nanArr(nH), SLP: nanArr(nH), V: nanArr(nH), PK: nanArr(nH), IA: nanArr(nH),
      wx: new Int8Array(nH).fill(-1), wxs: new Array(nH), dist: new Uint8Array(nH).fill(255),
      dayY: new Int16Array(nDays), dayM: new Int8Array(nDays), dayD: new Int8Array(nDays), dayDoy: new Int16Array(nDays), nObs: 0
    };
    for (let i = 0; i < nDays; i++) {
      const dt = new Date((t0 + i) * 864e5);
      g.dayY[i] = dt.getUTCFullYear(); g.dayM[i] = dt.getUTCMonth(); g.dayD[i] = dt.getUTCDate();
      g.dayDoy[i] = doyOf(g.dayM[i], g.dayD[i]);
    }
    return g;
  }
  const dayIndex = (g, y, m0, d) => Math.round(Date.UTC(y, m0, d) / 864e5) - g.t0;

  /* METAR helpers */
  const SKY = { CLR: 0, SKC: 0, NSC: 0, NCD: 0, CAVOK: 0, FEW: 1, SCT: 2, BKN: 3, OVC: 4, VV: 4 };
  /** Returns [category, ceiling ft]. Ceiling is Infinity when cover is known but no layer is broken or worse. */
  function sky(covers, heights) {
    let best = -1, ceil = Infinity;
    for (let k = 0; k < covers.length; k++) {
      const s = (covers[k] || '').trim(), v = SKY[s];
      if (v === undefined) continue;
      if (v > best) best = v;
      if (v >= 3) { const h = +heights[k]; if (isFinite(h) && h < ceil) ceil = h; }
    }
    return best < 0 ? [NaN, NaN] : [best, ceil];
  }
  /** Classify present weather: -1 unknown, 0 no precipitation, 1 liquid, 2 frozen, 3 both. */
  function wxClass(s) {
    if (!s || s === 'M') return -1;
    const t = s.replace(/(BL|DR)(SN|DU|SA)/g, '').replace(/VC\w+/g, '');
    const frozen = /SN|SG|PL|IP|GS|IC/.test(t), liquid = /RA|DZ/.test(t);
    if (frozen && liquid) return 3; if (frozen) return 2; if (liquid) return 1;
    if (/UP/.test(t)) return -1;
    return 0;
  }
  const num = (s) => { if (s === undefined) return NaN; s = String(s).trim(); if (s === '' || s === 'M' || s === 'null' || s === 'None' || s === 'T') return NaN; const v = +s; return isFinite(v) ? v : NaN; };
  const numT = (s) => (String(s).trim() === 'T' ? 0.0001 : num(s)); // trace counts as a token amount

  /** Parse an IEM asos.py CSV chunk into the grid (nearest-to-the-hour observation per hour). */
  function ingestIEM(g, text) {
    const lines = text.split('\n'); let header = null, n = 0;
    for (let li = 0; li < lines.length; li++) {
      const line = lines[li]; if (!line || line[0] === '#') continue;
      const f = line.split(',');
      if (!header) { header = {}; f.forEach((k, i) => (header[k.trim()] = i)); continue; }
      const v = f[header.valid]; if (!v || v.length < 16) continue;
      const y = +v.slice(0, 4), mo = +v.slice(5, 7) - 1, d = +v.slice(8, 10), H = +v.slice(11, 13), Mi = +v.slice(14, 16);
      const di = dayIndex(g, y, mo, d); if (di < 0 || di >= g.nDays) continue;
      const h = di * 24 + H + (Mi >= 30 ? 1 : 0); if (h < 0 || h >= g.nH) continue;
      const dist = Mi >= 30 ? 60 - Mi : Mi;
      if (dist >= g.dist[h]) continue;
      g.dist[h] = dist; n++;
      g.T[h] = num(f[header.tmpf]); g.Td[h] = num(f[header.dwpf]);
      const kt = num(f[header.sknt]); g.W[h] = isNaN(kt) ? NaN : kt * 1.150779;
      g.D[h] = num(f[header.drct]);
      const gk = num(f[header.gust]); g.G[h] = isNaN(gk) ? NaN : gk * 1.150779;
      const [cat, ceil] = sky([f[header.skyc1], f[header.skyc2], f[header.skyc3], f[header.skyc4]],
        [f[header.skyl1], f[header.skyl2], f[header.skyl3], f[header.skyl4]]);
      g.C[h] = cat; g.ceil[h] = ceil;
      g.P[h] = num(f[header.p01i]);
      const w = (f[header.wxcodes] || '').trim();
      g.wx[h] = wxClass(w); g.wxs[h] = w && w !== 'M' ? w : undefined;
      if (header.alti !== undefined) g.A[h] = num(f[header.alti]);
      if (header.mslp !== undefined) g.SLP[h] = num(f[header.mslp]);
      if (header.vsby !== undefined) g.V[h] = num(f[header.vsby]);
      if (header.peak_wind_gust !== undefined) { const pk = num(f[header.peak_wind_gust]); g.PK[h] = isNaN(pk) ? NaN : pk * 1.150779; }
      if (header.ice_accretion_1hr !== undefined) g.IA[h] = numT(f[header.ice_accretion_1hr]);
    }
    g.nObs += n; return n;
  }

  /** After ingestion: quality checks, precipitation semantics, derived hourly fields. */
  function finalize(g) {
    for (let h = 0; h < g.nH; h++) {
      if (!(g.T[h] > -80 && g.T[h] < 135)) g.T[h] = NaN;
      if (!(g.Td[h] > -90 && g.Td[h] <= (isNaN(g.T[h]) ? 100 : g.T[h] + 1.5))) g.Td[h] = NaN;
      if (!(g.W[h] >= 0 && g.W[h] < 160)) g.W[h] = NaN;
      if (!(g.G[h] >= 0 && g.G[h] < 220)) g.G[h] = NaN;
      if (!(g.D[h] >= 0 && g.D[h] <= 360)) g.D[h] = NaN;
      if (!(g.P[h] >= 0 && g.P[h] < 8)) g.P[h] = NaN;
      if (!(g.A[h] > 27 && g.A[h] < 32)) g.A[h] = NaN;
      if (!(g.SLP[h] > 900 && g.SLP[h] < 1090)) g.SLP[h] = NaN;
      if (!(g.V[h] >= 0 && g.V[h] <= 100)) g.V[h] = NaN;
      if (!(g.PK[h] >= 0 && g.PK[h] < 260)) g.PK[h] = NaN;
      if (!(g.IA[h] >= 0 && g.IA[h] < 3)) g.IA[h] = NaN;
    }
    g.precipShift = 1; // hour bins hold the hour ending near :53
    const present = (h) => !isNaN(g.T[h]) || !isNaN(g.W[h]);
    // Precipitation: decide per year whether a missing hourly amount means "no report" or "zero".
    for (let y = g.y0; y <= g.y1; y++) {
      const h0 = dayIndex(g, y, 0, 1) * 24, h1 = Math.min(g.nH, dayIndex(g, y + 1, 0, 1) * 24);
      let nPres = 0, nNum = 0, nZero = 0;
      for (let h = h0; h < h1; h++) { if (present(h)) nPres++; if (!isNaN(g.P[h])) { nNum++; if (g.P[h] === 0) nZero++; } }
      const impliedZero = nNum > 0 && nNum / Math.max(1, nPres) < 0.5 && nZero / nNum < 0.05;
      if (impliedZero) for (let h = h0; h < h1; h++) if (isNaN(g.P[h]) && present(h)) g.P[h] = 0;
    }
    g.ptype = new Int8Array(g.nH);
    let nP = 0, nC = 0, nT = 0, nW = 0, nTd = 0;
    for (let h = 0; h < g.nH; h++) {
      const T = g.T[h];
      if (!isNaN(T)) nT++; if (!isNaN(g.W[h])) nW++; if (!isNaN(g.Td[h])) nTd++;
      if (!isNaN(g.P[h])) nP++; if (!isNaN(g.C[h])) nC++;
      const p = g.P[h];
      if (p > 0.0002) {
        let c = g.wx[h];
        if (c <= 0) { // no usable present-weather code: use a wet-bulb approximation
          const tw = isNaN(g.Td[h]) ? T : T - (T - g.Td[h]) / 3;
          c = isNaN(tw) ? 1 : tw <= 33.5 ? 2 : 1;
        }
        g.ptype[h] = c;
      }
    }
    let nA = 0, nV = 0; for (let h = 0; h < g.nH; h++) { if (!isNaN(g.A[h]) || !isNaN(g.SLP[h])) nA++; if (!isNaN(g.V[h])) nV++; }
    g.has = { T: nT > 0.05 * g.nH, Td: nTd > 0.05 * g.nH, W: nW > 0.05 * g.nH, P: nP > 0.05 * g.nH, C: nC > 0.05 * g.nH, A: nA > 0.05 * g.nH, V: nV > 0.05 * g.nH, snow: false };
    g.routinePresent = g.dist.map((v)=>v !== 255 ? 1 : 0);
    delete g.dist;
    return g;
  }
  function qcGrid(g) {
    const flags = [], N = g.nH, cap = (n) => flags.length < 20000;
    const flag = (kind, i, v, val, reason) => { if (cap()) flags.push({ kind, i, v, val, reason }); };
    const near = (arr, h, dir, span = 2) => { for (let k = 1; k <= span; k++) { const j = h + dir * k; if (j >= 0 && j < N && !isNaN(arr[j])) return arr[j]; } return NaN; };
    const robust = (arr) => {
      const b = Array.from({ length: 288 }, () => []);
      for (let h = 0; h < N; h++) { const x = arr[h]; if (!isNaN(x)) b[g.dayM[(h / 24) | 0] * 24 + (h % 24)].push(x); }
      return b.map((v) => { if (v.length < 30) return null; v.sort((a, c) => a - c); const med = v[v.length >> 1], dev = v.map((x) => Math.abs(x - med)).sort((a, c) => a - c); return { med, sd: Math.max(2, dev[dev.length >> 1] * 1.4826) }; });
    };
    const tempQC = (arr, name, extra) => {
      const st = robust(arr);
      for (let h = 0; h < N; h++) {
        const x = arr[h]; if (isNaN(x)) continue; let why = null;
        if (x < -80 || x > 130) why = 'outside physical limits';
        else {
          const s2 = st[g.dayM[(h / 24) | 0] * 24 + (h % 24)];
          if (s2 && Math.abs(x - s2.med) > Math.max(6 * s2.sd, 35)) why = `${Math.round(Math.abs(x - s2.med))}° from the usual value for this month and hour`;
          else { const a = near(arr, h, -1), b = near(arr, h, 1); if (!isNaN(a) && !isNaN(b) && ((x - a > 25 && x - b > 25) || (a - x > 25 && b - x > 25))) why = 'isolated spike against the neighboring hours'; }
        }
        if (!why && extra) why = extra(h, x);
        if (why) { flag('hour', h, name, x, why); arr[h] = NaN; }
      }
    };
    tempQC(g.T, 'temperature');
    tempQC(g.Td, 'dew point', (h, x) => (!isNaN(g.T[h]) && x > g.T[h] + 1.5 ? 'dew point above the temperature' : null));
    for (let h = 0; h < N; h++) {
      const W = g.W[h];
      if (W > 100) { flag('hour', h, 'wind', W, 'sustained wind above 100 mph'); g.W[h] = NaN; }
      const gustOk = (val) => {
        if (val > 150) return false;
        if (val < 60) return true;
        if (g.W[h] >= 0.25 * val) return true;
        for (let j = h - 3; j <= h + 3; j++) { if (j === h || j < 0 || j >= N) continue; if (g.W[j] >= 0.3 * val || g.G[j] >= 0.5 * val || g.PK[j] >= 0.5 * val) return true; }
        return false;
      };
      const G = g.G[h];
      if (!isNaN(G)) {
        if (!isNaN(g.W[h]) && G < g.W[h] - 1) { flag('hour', h, 'gust', G, 'gust lower than the sustained wind'); g.G[h] = NaN; }
        else if (!gustOk(G)) { flag('hour', h, 'gust', G, 'not supported by the winds and gusts around it'); g.G[h] = NaN; }
      }
      const PK = g.PK[h];
      if (!isNaN(PK) && !gustOk(PK)) { flag('hour', h, 'peak wind', PK, 'not supported by the winds and gusts around it'); g.PK[h] = NaN; }
      const S = g.SLP[h];
      if (!isNaN(S)) {
        let why = S < 925 || S > 1070 ? 'outside physical limits' : null;
        if (!why) { const a = near(g.SLP, h, -1), b = near(g.SLP, h, 1); if (!isNaN(a) && !isNaN(b) && ((S - a > 10 && S - b > 10) || (a - S > 10 && b - S > 10))) why = 'isolated spike against the neighboring hours'; }
        if (why) { flag('hour', h, 'sea-level pressure', S, why); g.SLP[h] = NaN; }
      }
      const A = g.A[h]; if (!isNaN(A) && (A < 27 || A > 31.6)) { flag('hour', h, 'altimeter', A, 'outside physical limits'); g.A[h] = NaN; }
      const P = g.P[h];
      if (P > 5) { flag('hour', h, 'precipitation', P, 'more than 5 in in an hour'); g.P[h] = NaN; }
      else if (P >= 2) { const a = near(g.P, h, -1, 1), b = near(g.P, h, 1, 1); if (!(a > 0.05) && !(b > 0.05) && !/TS|RA|SN|DZ|PL|GR|UP/.test(g.wxs[h - 1] || '') && !/TS|RA|SN|DZ|PL|GR|UP/.test(g.wxs[h] || '')) { flag('hour', h, 'precipitation', P, 'isolated large amount with no precipitation reported'); g.P[h] = NaN; } }
      const V = g.V[h]; if (!isNaN(V) && (V < 0 || V > 99)) { flag('hour', h, 'visibility', V, 'outside reportable values'); g.V[h] = NaN; }
    }
    const cli = g.iemDaily || g.cli;
    if (cli) {
      let cum = 0, have = 0, tot = 0;
      for (let d = 0; d < g.nDays; d++) {
        if (g.dayM[d] === 6 && g.dayD[d] === 1) { cum = 0; have = 0; tot = 0; }
        const sn = cli.snow[d];
        if (sn > 40) { flag('day', d, 'snowfall', sn, 'more than 40 in in a day'); cli.snow[d] = NaN; }
        else if (sn >= 2 && cli.tmin[d] > 36) { flag('day', d, 'snowfall', sn, 'snowfall on a day that stayed above freezing'); cli.snow[d] = NaN; }
        tot++; if (!isNaN(cli.snow[d])) { cum += cli.snow[d]; have++; }
        const dp = cli.depth[d];
        if (!isNaN(dp) && dp > 0) {
          let why = null;
          if (dp > 120) why = 'more than 120 in on the ground';
          else if (have >= 0.9 * tot && tot > 20 && dp > cum + 6) why = `more snow on the ground (${Math.round(dp)} in) than fell all season (${Math.round(cum)} in)`;
          else { const a = d > 0 ? cli.depth[d - 1] : NaN, b = d + 1 < g.nDays ? cli.depth[d + 1] : NaN, s0 = isNaN(sn) ? 0 : sn; if (!isNaN(a) && !isNaN(b) && dp >= a + s0 + 8 && dp >= b + 8) why = 'one-day jump in depth with no matching snowfall'; }
          if (why) { flag('day', d, 'snow depth', dp, why); cli.depth[d] = NaN; }
        }
        if (cli.precip[d] > 15) { flag('day', d, 'precipitation (daily report)', cli.precip[d], 'more than 15 in in a day'); cli.precip[d] = NaN; }
      }
    }
    return flags;
  }
const fs=require('node:fs'),z=require('node:zlib'),path=require('node:path');
const base=process.argv[2]||'data',last=new Date().getUTCFullYear()-1;
const finite=Number.isFinite, round=x=>Math.round(x*100)/100;
const monthDays=[31,29,31,30,31,30,31,31,30,31,30,31];
function summary(entries){
 if(!entries.length)return null;
 entries.sort((a,b)=>a[0]-b[0]);
 let v=entries.map(e=>e[0]);
 return [v.length,round(v.reduce((a,b)=>a+b,0)/v.length),...[.1,.5,.9].map(p=>round(quantileSorted(v,p))),
 round(v[0]),entries[0][1],round(v.at(-1)),entries.at(-1)[1]];
}
function summarizeSlot(g,days,h){
 const cols=Array.from({length:8},()=>[]),counts=new Array(24).fill(0);
 for(let day of days){
  const i=day*24+h,y=g.dayY[day],t=g.T[i],td=g.Td[i],w=g.W[i],dir=g.D[i],v=g.V[i],sky=g.C[i];
  [t,td,Math.min(100,rhFromTTd(t,td)),w,g.G[i],v,heatIndexF(t,td),windChillF(t,w)].forEach((x,j)=>{if(finite(x))cols[j].push([x,y])});
  if(w===0)counts[8]++;else if(w>0&&finite(dir))counts[Math.round(dir/45)%8]++;
  if(finite(sky))counts[9+sky]++;
  if(g.routinePresent[i]){
   counts[14]++;
   const code=(g.wxs[i]||'').replace(/VC\w+/g,'');
   [/RA|DZ/,/(?:^|[^L])SN|SG/,/FG/,/TS/].forEach((re,j)=>{if(re.test(code.replace(/(?:BL|DR)SN/g,'')))counts[15+j]++});
  }
  if(finite(v)){counts[19]++;[1,3,5].forEach((lim,j)=>{if(v<lim)counts[20+j]++})}
  if(finite(g.G[i]))counts[23]++;
 }
 return [...cols.map(summary),counts]
}
function processStation(id,st){
 const dir=path.join(base,id),g=createGrid(1991,last+1),loaded=[],eventYears=[];
 for(const y of st.years.filter(y=>y>=1991&&y<=last+1).sort()){
  let p=path.join(dir,y+'.csv');
  let raw=fs.existsSync(p)?fs.readFileSync(p):z.gunzipSync(fs.readFileSync(p+'.gz'));
  if(ingestIEM(g,raw.toString())){
   eventYears.push(y);
   if(y<=last)loaded.push(y)
  }
 }
 if(!loaded.length)return;
 finalize(g);const flags=qcGrid(g).length;
 require('./events/build.cjs')(dir,g,{rhFromTTd,heatIndexF,windChillF});
 for(const [from,to] of [[1991,2020],[1991,last],[last-9,last]]){
  const days=Array.from({length:12},()=>Array.from({length:32},()=>[])),buckets=Array.from({length:365},()=>[]);
  for(let i=0;i<g.nDays;i++)if(g.dayY[i]>=from&&g.dayY[i]<=to){
   days[g.dayM[i]][g.dayD[i]].push(i);buckets[g.dayDoy[i]].push(i)
  }
  let reports=0;
  for(let m=0;m<12;m++){
   const rows=[],samples={};
   for(let d=1;d<=monthDays[m];d++){
    const ord=doyOf(m,d);
    for(let k=-7;k<=7;k++){
     const j=(ord+k+365)%365;
     if(!samples[j])samples[j]=Array.from({length:24},(_,h)=>[g.T,g.Td].map(field=>buckets[j].map(i=>field[i*24+h]).filter(finite).map(round).sort((a,b)=>a-b)))
    }
    for(let h=0;h<24;h++){
     let slot=summarizeSlot(g,days[m][d],h);
     reports+=slot[8][14];
     for(let v=0;v<2;v++){
      let a=[];
      for(let k=-7;k<=7;k++)a.push(...samples[(ord+k+365)%365][h][v]);
      a.sort((a,b)=>a-b);
      slot.push(a.length>=30?[a.length,...[.1,.5,.9].map(q=>round(quantileSorted(a,q)))]:null)
     }
     rows.push(slot)
    }
   }
   const payload={id,from,to,month:m+1,rows,samples};
   fs.writeFileSync(path.join(dir,'hourly-'+from+'-'+to+'-'+(m+1)+'.gzdata'),z.gzipSync(JSON.stringify(payload),{level:7}));
  }
  console.log(id,from,to,reports,'reports');
 }
 return {name:st.meta.name,tz:st.meta.tz,lat:st.meta.lat,lon:st.meta.lon,loaded,eventYears,flags}
}
const stations={},index=JSON.parse(fs.readFileSync(path.join(base,'index.json')));
for(const [id,st] of Object.entries(index.stations)){
 if(!/^[A-Z0-9]{4}$/.test(id)||process.argv[3]&&id!==process.argv[3])continue;
 try{stations[id]=processStation(id,st)}catch(e){console.error(id,e);process.exitCode=1}
}
fs.writeFileSync(path.join(base,'hourly.json'),JSON.stringify({last,stations,eventVersion:2,eventLast:last+1,
 eventThrough:new Date(Date.now()-86400000).toISOString().slice(0,10)}));
