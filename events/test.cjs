const assert=require('node:assert/strict'),{search,missing}=require('./engine.js');
const q={mode:'hour',from:'1991-12-31',to:'1992-01-01',months:[12,1],h0:22,h1:2,duration:3,join:'all',rules:[['V','le',.25],['wx','eq',7],['wind','ge',35]]};
const i=365*24-2,data={V:[],wx:[],wind:[],high:[]};
for(let h=i;h<i+5;h++){data.V[h]=25;data.wx[h]=12800;data.wind[h]=3500}
assert.deepEqual(search(q,data).list,[[i,i+4,.25,i]]);
data.V[i+2]=missing;
assert.equal(search(q,data).list.length,0);
assert.equal(search({...q,join:'any'},data).hits,5);
assert.equal(search({...q,months:[12]},data).hits,0);
data.high[364]=9000;data.high[365]=9300;
assert.deepEqual(search({...q,mode:'day',duration:2,rules:[['high','ge',90]]},data).list,[[364,365,93,365]]);
assert.equal(search({...q,mode:'day',duration:2,rules:[['high','gt',90]]},data).hits,0);
assert.equal(search({...q,rules:[['wind','ge',35],['high','gt',90]]},data).hits,3);
assert.equal(search({...q,from:'1992-02-29',to:'1992-02-29',months:[2],h0:0,h1:23},data).eligible,24);

data.wx[364*24]=data.wx[364*24+1]=data.wx[364*24+2]=data.wx[i+2]=missing;
assert.equal(search({...q,join:'any',rules:[['wind','ge',35],['high','ge',90]]},data).hits,0);
console.log('Event tests passed')
