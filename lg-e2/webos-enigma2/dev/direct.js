(async()=>{var w=ms=>new Promise(r=>setTimeout(r,ms)),out=[],v=E2.video;
async function one(name,url,opt){var t0=performance.now(),a={},h=e=>{if(!a[e.type])a[e.type]=Math.round(performance.now()-t0);};var K=['loadedmetadata','canplay','playing','error','waiting'];K.forEach(k=>v.addEventListener(k,h));
 v.removeAttribute('src');v.innerHTML='';var s=document.createElement('source');s.src=url;s.type='video/mp2t'+(opt?';mediaOption='+encodeURIComponent(JSON.stringify(opt)):'');v.appendChild(s);v.load();v.play().catch(()=>{});
 var run=0;for(var i=0;i<150;i++){await w(60);if(v.currentTime>0.1){run=Math.round(performance.now()-t0);break;}}
 var c=v.currentTime;await w(4000);out.push(name+' runs '+run+' in4s '+(v.currentTime-c).toFixed(2)+' '+JSON.stringify(a)+' '+v.videoWidth+(v.error?v.error.message:''));K.forEach(k=>v.removeEventListener(k,h));v.pause();v.innerHTML='';v.load();await w(800);}
var U=window.RECEIVER+'/1:0:19:2B66:3F3:1:C00000:0:0:0:',L={option:{transmission:{contentsType:'LIVE'}}};
await one('direct live',U,L);await one('direct plain',U,null);await one('direct live again',U,L);
return out.join('\n');})()
