(async()=>{var out={},keep=[];const ask=(u,p,ms)=>new Promise(r=>{var t=setTimeout(()=>r('timeout'),ms||3000);keep.push(E2.call('luna://'+u,p||{},o=>{clearTimeout(t);r(o);}));});
const H='com.webos.service.hybridtvapiserver/',cut=o=>JSON.stringify(o).replace(/(token|key|session)[^,]*/ig,'$1..').slice(0,260);
out.before=cut(await ask(H+'getServerUrl'));out.status=cut(await ask(H+'getChannelStatus'));out.start=cut(await ask(H+'start',{subscribe:true},5000));out.after=cut(await ask(H+'getServerUrl'));out.status2=cut(await ask(H+'getChannelStatus'));
for(const k of ['com.webos.service.legacybroadcast.programPF:4','com.webos.service.legacybroadcast.programSCH:4'])out[k]=cut(await ask('com.webos.epgdb/find',{query:{from:k,limit:2}}));
window.hyb=keep;return JSON.stringify(out,null,1);})()
