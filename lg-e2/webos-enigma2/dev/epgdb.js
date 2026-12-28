(async()=>{var out={},keep=[];const ask=(u,p,ms)=>new Promise(r=>{var t=setTimeout(()=>r('timeout'),ms||5000);keep.push(E2.call('luna://'+u,p||{},o=>{clearTimeout(t);r(o);}));});
const K='com.webos.service.legacybroadcast.';
var a=await ask('com.webos.epgdb/find',{query:{from:K+'programPF:4',limit:1}});out.pf=a.results&&a.results[0];
a=await ask('com.webos.epgdb/find',{query:{from:K+'programPF:4',limit:500},count:true},9000);out.n=[a.results&&a.results.length,a.count,a.next?'more':'',a.errorText];
if(a.results){var s={};a.results.forEach(x=>{s[x.signalChannelId]=(s[x.signalChannelId]||0)+1;});out.channels=Object.keys(s).length;out.now=a.results.filter(x=>x.signalChannelId==='233_153_1').map(x=>[x.programName,x.startTime,x.endTime,x.isPresent]);}
a=await ask('com.webos.epgdb/find',{query:{from:K+'programSCH:4',limit:1},count:true},9000);out.sch=[a.count,a.results&&Object.keys(a.results[0])];
for(const k of ['channel:1','channelList:1','channel:4','channelInfo:4']){a=await ask('com.webos.epgdb/find',{query:{from:K+k,limit:1}});out[k]=JSON.stringify(a).slice(0,140);}
window.hyb=keep;return JSON.stringify(out,null,1);})()
