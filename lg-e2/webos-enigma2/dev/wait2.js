(async()=>{var w=ms=>new Promise(r=>setTimeout(r,ms)),out=[],v=E2.video;
async function one(name,set){var t0=performance.now(),a={},h=e=>{var t=Math.round(performance.now()-t0);if(!a[e.type]||e.type==='playing')a[e.type]=t;};
 var K=['loadedmetadata','canplay','playing','waiting','error','timeupdate'];K.forEach(k=>v.addEventListener(k,h));set();var c0=0,run=0;
 for(var i=0;i<100;i++){await w(80);if(v.currentTime>0.15&&!run){run=Math.round(performance.now()-t0);break;}}
 var x=v.currentTime;await w(1500);out.push(name+' runs '+run+' in1.5s '+(v.currentTime-x).toFixed(2)+' '+JSON.stringify(a)+(v.error?v.error.message:''));K.forEach(k=>v.removeEventListener(k,h));E2.stop();await w(600);}
var B='http://127.0.0.1:8899/ts/h264mp2.ts';
function src(u,opt){return ()=>{E2.play('about:blank');v.removeAttribute('src');v.innerHTML='';var s=document.createElement('source');s.src=u;s.type='video/mp2t'+(opt?';mediaOption='+encodeURIComponent(JSON.stringify(opt)):'');v.appendChild(s);v.load();v.play().catch(()=>{});};}
var L={contentsType:'LIVE'};
for(const [n,o] of [['type only',null],['live',{option:{transmission:L}}],['WebRTC',{option:{transmission:{contentsType:'WebRTC',trackType:'default'}}}],
 ['bc0',{option:{bufferControl:{userBufferCtrl:true,bufferingMinTime:0,bufferingMaxTime:1}}}],['bc ms',{option:{bufferControl:{userBufferCtrl:true,bufferingMinTime:300,bufferingMaxTime:1000}}}],
 ['ext',{option:{externalStreamingInfo:{bufferingCtrInfo:{preBufferByte:0,bufferMinLevel:0,bufferMaxLevel:0}}}}],['prebuf',{option:{bufferControl:{preBufferTime:{min:0,max:300}}}}],
 ['lowdelay',{option:{lowDelayMode:true,transmission:L}}],['uri live',{mediaTransportType:'URI',option:{transmission:L,bufferControl:{userBufferCtrl:true,bufferingMinTime:0,bufferingMaxTime:1}}}]]) await one(n,src(B,o));
return out.join('\n');})()
