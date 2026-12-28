(async()=>{var w=ms=>new Promise(r=>setTimeout(r,ms)),out=[],v=E2.video;v.muted=true;E2.stop();
for(const [n,u,t] of [['ts h264 mp2 (known good)','http://127.0.0.1:18097/good.ts',''],['lpcm ts','http://127.0.0.1:18097/lpcm.ts','video/mp2t'],['mkv h264 ac3','http://127.0.0.1:18097/f201.mkv','video/x-matroska'],['mkv dts','http://127.0.0.1:18097/f203.mkv','video/x-matroska'],['mkv xvid mp3','http://127.0.0.1:18097/f204.mkv','video/x-matroska']]){
 var ev=[],t0=performance.now(),h=e=>ev.push(e.type+Math.round(performance.now()-t0));var K=['loadedmetadata','playing','error','waiting'];K.forEach(k=>v.addEventListener(k,h));
 v.removeAttribute('src');v.innerHTML='';v.src=u;v.load();v.play().catch(()=>{});await w(7000);
 out.push(n+' t='+v.currentTime.toFixed(2)+' audio tracks '+(v.audioTracks?v.audioTracks.length:'?')+' '+v.videoWidth+' '+ev.join(' ')+(v.error?' '+v.error.message:''));K.forEach(k=>v.removeEventListener(k,h));v.pause();v.innerHTML='';v.load();await w(700);}
return out.join('\n');})()
