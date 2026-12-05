(() => {
'use strict';
const $ = selector => document.querySelector(selector);
const pages = {
  general: ['灯光与配色','调整键盘背光和顶部灯带的亮度与渐变色。'],
  touch: ['指尖热区','从按下的位置晕开，让连续敲击叠加局部热度。'],
  mouse: ['鼠标联动','设置点击时的亮起位置、渐变形状和消退速度。'],
  music: ['音乐律动','跟随系统播放的声音，从键盘中心向外扩散。']
};
const sliders = {
  mouse_speed: ['消退速度','控制鼠标灯效晕开和消退的快慢'],
  mouse_brightness: ['鼠标亮度','单独调整鼠标点击产生的亮度'],
  touch_brightness: ['指尖亮度','单独调整打字时的亮度'],
  music_brightness: ['音乐亮度','单独调整音乐层的亮度'],
  mouse_range: ['鼠标热区范围','控制鼠标点击时，键区和顶部灯带的光晕大小'],
  ambient_brightness: ['顶部灯带亮度','相对于键盘背光，0% 单独熄灭灯带'],
  brightness: ['整体亮度','键区和顶部灯带一起调节'],
  touch_speed: ['晕开速度','速度越快，热区消退也越快'],
  touch_range: ['热区范围','100% 约为五个键距'],
  music_speed: ['扩散速度','控制中心光波向外移动的速度'],
  music_range: ['最大范围','0% 可单独关闭音乐灯效'],
  music_sensitivity: ['音乐灵敏度','调高后，轻声和弱拍也能带动灯光']
};
const layout = JSON.parse($('#geometry').textContent);
let current='general', values, defaults, limits, api;
let pending={}, saving=false, retryTimer, pulses=[], beatTime=-10000, frameId=0, exampleKey=10;
let revision=0, applyingProfile=false;
let showSwatch=true;
const keys=[];
function message(text, error=false){$('#saved').textContent=text;$('#saved').classList.toggle('error',error)}
async function writeChanges(){
  if(saving || !Object.keys(pending).length) return;
  saving=true;
  const changes=pending; pending={};
  try {
    await api.save(changes);
    saving=false;
    if(Object.keys(pending).length) return writeChanges();
    message('已自动保存');
  } catch(e) {
    pending=Object.assign({},changes,pending); saving=false;
    message('保存失败 · 正在重试',true);
    clearTimeout(retryTimer); retryTimer=setTimeout(writeChanges,700);
  }
}
function update(changes){
  revision++;
  showSwatch=true;
  Object.assign(values,changes);Object.assign(pending,changes);
  message('正在保存…');writeChanges();syncControls();draw();
}
async function waitForSave(){
  const deadline=Date.now()+2000;
  while(saving||Object.keys(pending).length){
    if(Date.now()>=deadline)return false;
    await new Promise(resolve=>setTimeout(resolve,25));
  }
  return true;
}
const icon = n => '<i aria-hidden="true">&#x'+n+';</i>';
function heading(glyph,color,title,desc){
  return '<div class="cardhead"><span class="tile '+color+'">'+icon(glyph)+'</span><div><h2>'+title+'</h2><p>'+desc+'</p></div></div>';
}
function range(key){
  const [label,desc]=sliders[key], [min,max]=limits[key];
  return '<div class="row"><div><strong><label for="'+key+'">'+label+'</label></strong><p>'+desc+'</p></div><div class="range"><input type="range" id="'+key+'" data-range="'+key+'" min="'+min+'" max="'+max+'" step="1"><output for="'+key+'"></output></div></div>';
}
function rampHTML(){
  return '<div class="ramp-editor"><div class="ramp-ends"><span>中心</span><span>外缘</span></div><div class="ramp-area"><div class="ramp-track" title="点击添加色标"></div><div class="marks"></div></div><div class="stop-tools"><label>颜色<span class="stop-field"><input type="color" id="stopColor" aria-label="色标颜色"><input id="stopHex" aria-label="颜色 HEX" maxlength="7" spellcheck="false"></span></label><label>位置<span class="stop-field"><input id="stopPos" type="number" min="0" max="100" aria-label="色标位置">%</span></label><button class="quiet add" id="addStop">＋ 色标</button><button class="quiet" id="delStop">删除</button></div><p class="ramp-hint">拖动色标调节过渡位置，双击色标换色。</p></div>';
}
let selected=0;
function paletteAt(pos){
  const stops=values.gradient_stops;
  let i=1;
  while(i<stops.length-1&&pos>stops[i][0])i++;
  const [p,a]=stops[i-1], [q,b]=stops[i];
  return mix(rgb(b),rgb(a),clamp((q-pos)/(q-p))**2.2).map(Math.round);
}
function hex(rgb){return '#'+rgb.map(n=>n.toString(16).padStart(2,'0')).join('').toUpperCase()}
function commitStops(stops){
  update({gradient_stops:stops,core:stops[0][1],edge:stops[stops.length-1][1]});
}
function moveStop(pos){
  if(!Number.isFinite(pos))return;
  const stops=values.gradient_stops.map(s=>s.slice());
  const lo=selected?stops[selected-1][0]+1:0, hi=selected+1<stops.length?stops[selected+1][0]-1:100;
  stops[selected][0]=Math.min(hi,Math.max(lo,Math.round(pos)));commitStops(stops);
}
function addStop(pos){
  const stops=values.gradient_stops.map(s=>s.slice());
  if(stops.length>=8)return;
  if(pos===undefined){
    const free=Array.from({length:101},(_,i)=>i).map(p=>Math.min(...stops.map(s=>Math.abs(p-s[0]))));
    pos=free.indexOf(Math.max(...free));
  }
  if(stops.some(s=>s[0]===pos))return;
  stops.push([pos,hex(paletteAt(pos))]);stops.sort((a,b)=>a[0]-b[0]);selected=stops.findIndex(s=>s[0]===pos);
  commitStops(stops);
}
function delStop(){
  if(values.gradient_stops.length<=2)return;
  const stops=values.gradient_stops.filter((_,i)=>i!==selected);selected=Math.min(selected,stops.length-1);commitStops(stops);
}
function stopPosition(ev){
  const rect=$('.ramp-track').getBoundingClientRect();return Math.round(100*clamp((ev.clientX-rect.left)/rect.width));
}
function syncRamp(){
  const track=$('.ramp-track');if(!track)return;
  const stops=values.gradient_stops;selected=Math.min(stops.length-1,selected);
  const samples=[...new Set([...Array.from({length:51},(_,i)=>i*2),...stops.map(s=>s[0])])].sort((a,b)=>a-b);
  track.style.background='linear-gradient(90deg,'+samples.map(p=>hex(paletteAt(p))+' '+p+'%').join(',')+')';
  track.onclick=e=>addStop(stopPosition(e));
  const marks=$('.marks');
  if(marks.childElementCount!==stops.length){
    marks.replaceChildren();
    stops.forEach((_,i)=>{
      const b=document.createElement('button');b.className='ramp-mark';b.setAttribute('role','slider');b.setAttribute('aria-label','色标 '+(i+1));
      b.onpointerdown=e=>{selected=i;b.setPointerCapture(e.pointerId);syncRamp()};
      b.onpointermove=e=>{if(b.hasPointerCapture(e.pointerId))moveStop(stopPosition(e))};
      b.ondblclick=()=>$('#stopColor').click();b.onfocus=()=>{selected=i;syncRamp()};
      b.onkeydown=e=>{if(e.key==='Delete'){delStop();return}if(['ArrowLeft','ArrowRight','Home','End'].includes(e.key)){e.preventDefault();moveStop(e.key==='Home'?0:e.key==='End'?100:values.gradient_stops[i][0]+(e.key==='ArrowLeft'?-1:1)*(e.shiftKey?10:1))}};
      marks.append(b);
    });
  }
  [...marks.children].forEach((b,i)=>{const [p,c]=stops[i];b.style.left=p+'%';b.style.setProperty('--stop',c);b.setAttribute('aria-selected',i===selected);b.setAttribute('aria-valuenow',p);b.title=c+' · '+p+'%'});
  const [pos,color]=stops[selected];$('#stopColor').value=color;$('#stopHex').value=color;$('#stopPos').value=pos;
  function setColor(c){if(!/^#[0-9a-f]{6}$/i.test(c)){syncRamp();return}const v=stops.map(s=>s.slice());v[selected][1]=c.toUpperCase();commitStops(v)}
  $('#stopColor').oninput=e=>setColor(e.target.value);
  $('#stopHex').onchange=e=>setColor(e.target.value);$('#stopPos').onchange=e=>moveStop(e.target.valueAsNumber);
  $('#addStop').disabled=stops.length>=8;$('#delStop').disabled=stops.length<=2;
  $('#addStop').onclick=()=>addStop();$('#delStop').onclick=delStop;
}
function choice(warm,title,sub){
  return '<button class="choice" data-warm="'+warm+'"><span class="orb '+(warm?'warm':'')+'"></span><span><b>'+title+'</b><small>'+sub+'</small></span><span class="check">'+icon('E930')+'</span></button>';
}
function optionRow(key,label,options){
  const buttons=Object.entries(options).map(([value,text])=>
    '<button type="button" data-option="'+key+'" data-value="'+value+'">'+text+'</button>').join('');
  return '<div class="row"><strong>'+label+'</strong><div class="seg" role="group" aria-label="'+label+'">'+buttons+'</div></div>';
}
function mouseControls(){
  const trigger=heading('E962','blue','点击效果','设置触发按键和点亮的区域。')+
    '<div class="row"><strong id="mouseLabel">鼠标点击联动</strong><button id="mouseClicks" class="quiet" role="switch" aria-labelledby="mouseLabel"></button></div>'+
    optionRow('mouse_buttons','触发按键',{both:'左右键',left:'仅左键',right:'仅右键'})+
    optionRow('mouse_shape','形状',{linear:'矩形渐变',spot:'圆形热区'})+
    optionRow('mouse_side','起亮位置',{right:'键盘右侧',left:'键盘左侧'})+
    optionRow('mouse_strip','鼠标联动顶部灯带',{true:'开启',false:'关闭'});
  const appearance=heading('E790','violet','鼠标配色与手感','调整后可在键盘预览中试播一次点击。')+
    optionRow('mouse_color_mode','鼠标配色',{follow:'跟随指尖',custom:'独立配色'})+
    '<div class="row" id="mouseColors"><label>亮心 <input type="color" id="mouse_core"></label><label>外缘 <input type="color" id="mouse_edge"></label></div>'+
    range('mouse_range')+range('mouse_speed')+range('mouse_brightness');
  return [trigger,appearance];
}
function render(){
  showSwatch=true;
  $('#pageTitle').textContent=pages[current][0];$('#intro').textContent=pages[current][1];
  document.querySelectorAll('.nav').forEach(b=>{const active=b.dataset.page===current;b.classList.toggle('active',active);if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
  let body;
  if(current==='general') body=heading('E790','blue','全局配色','设置中心到外缘的颜色过渡。')+rampHTML()+range('brightness')+range('ambient_brightness')+'<div class="row"><div><strong>我的方案</strong><p>保存当前配色和参数，一键切换</p></div><div class="profilebox"><input id="profileName" maxlength="48" placeholder="新方案名称"><button class="quiet" id="storeProfile">保存</button><select aria-label="已保存的方案" id="profileList"></select><button class="quiet" id="loadProfile">应用</button></div></div>';
  if(current==='touch') body=heading('E815','violet','指尖热区','选择按键颜色，再调整晕开的手感。')+'<div class="choices">'+choice(false,'跟随全局配色','使用中心色与外缘色')+choice(true,'经典暖色','暖黄中心 · 橙红外缘')+'</div>'+range('touch_speed')+range('touch_range');
  if(current==='touch') body+=range('touch_brightness');
  if(current==='music') body=heading('E8D6','green','音乐效果','选择中心光波，或让低、中、高频分别点亮键盘左、中、右区。')+'<div class="choices"><button class="choice" data-mode="radial">中心扩散</button><button class="choice" data-mode="spectrum">三频分区</button></div>'+range('music_speed')+range('music_range')+range('music_sensitivity');
  if(current==='music') body+=range('music_brightness');
  const cards=current==='mouse'?mouseControls():[body];
  $('#controls').innerHTML=cards.map(content=>'<section class="card">'+content+'</section>').join('');
  $('#sample').textContent=current==='mouse'?'模拟点击':'模拟节拍';
  document.querySelectorAll('[data-range]').forEach(el=>el.oninput=()=>update({[el.id]:Number(el.value)}));
  document.querySelectorAll('[data-warm]').forEach(el=>el.onclick=()=>{update({warm_touch:el.dataset.warm==='true'});tap(exampleKey)});
  document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>update({music_mode:b.dataset.mode}));
  if(current==='mouse'){
    $('#mouseClicks').onclick=()=>update({mouse_clicks:!values.mouse_clicks});
    document.querySelectorAll('[data-option]').forEach(b=>b.onclick=()=>{
      const {option,value}=b.dataset;
      update({[option]:option==='mouse_strip'?value==='true':value});
    });
    for(const key of ['mouse_core','mouse_edge']) $('#'+key).oninput=e=>update({[key]:e.target.value.toUpperCase()});
  }
  if(current==='general')bindProfiles();
  syncControls();draw();
}
async function bindProfiles(){
  const list=$('#profileList'),load=$('#loadProfile'),store=$('#storeProfile'),nameField=$('#profileName');
  async function refresh(name){
    const names=await api.profile('list','');
    if(!list.isConnected)return;
    list.replaceChildren(...names.map(n=>new Option(n,n)));
    if(!names.length)list.add(new Option('尚无方案',''));
    if(name)list.value=name;
    load.disabled=!names.length;
  }
  store.onclick=async()=>{
    const name=nameField.value.trim();
    if(!name){message('请输入方案名称',true);return}
    store.disabled=true;
    try{
      if(!await waitForSave()){message('请等待当前设置保存',true);return}
      await api.profile('save',name);
      await refresh(name);
      if(nameField.value.trim()===name)nameField.value='';
      message('方案已保存');
    }
    catch(e){message('保存失败，请检查名称是否重复',true)}
    finally{store.disabled=false}
  };
  load.onclick=async()=>{
    if(saving||Object.keys(pending).length){message('请等待当前设置保存');return}
    applyingProfile=true;revision++;$('#controls').inert=true;
    try{values=await api.profile('apply',list.value);syncControls();draw();message('已应用方案')}
    catch(e){message('无法读取方案',true)}
    finally{applyingProfile=false;revision++;$('#controls').inert=false}
  };
  try{await refresh()}catch(e){if(list.isConnected)message('无法读取方案列表',true)}
}
function syncControls(){
  const mouseSwitch=$('#mouseClicks');
  if(mouseSwitch){
    mouseSwitch.setAttribute('aria-checked',String(values.mouse_clicks));
    mouseSwitch.textContent=values.mouse_clicks?'已开启':'已关闭';
    document.querySelectorAll('[data-option]').forEach(b=>b.setAttribute('aria-pressed',String(values[b.dataset.option])===b.dataset.value));
    $('#mouseColors').hidden=values.mouse_color_mode!=='custom';
    for(const key of ['mouse_core','mouse_edge']) $('#'+key).value=values[key];
  }
  document.querySelectorAll('[data-mode]').forEach(b=>{b.classList.toggle('selected',values.music_mode===b.dataset.mode);b.setAttribute('aria-pressed',values.music_mode===b.dataset.mode)});

  document.documentElement.style.setProperty('--edge',values.edge);
  document.documentElement.style.setProperty('--core',values.core);
  syncRamp();
  document.querySelectorAll('[data-warm]').forEach(el=>{const on=(el.dataset.warm==='true')===values.warm_touch;el.classList.toggle('selected',on);el.setAttribute('aria-pressed',on)});
  document.querySelectorAll('[data-range]').forEach(el=>{
    const v=values[el.id];el.value=v;el.style.setProperty('--pct',100*(v-el.min)/(el.max-el.min)+'%');
    el.nextElementSibling.textContent=el.id.endsWith('_speed')?(v/100).toFixed(2)+'×':v+'%';
    el.setAttribute('aria-valuetext',el.nextElementSibling.textContent);
  });

}
function keyName(u){
  if(u>=4&&u<=29)return String.fromCharCode(61+u);
  if(u>=30&&u<=39)return (u-29)%10+'';
  if(u>=58&&u<=69)return 'F'+(u-57);
  if(u>=89&&u<=97)return ''+(u-88);
  const names={0:'Fn',40:'Enter',41:'Esc',42:'Back',43:'Tab',44:'Space',45:'−',46:'=',47:'[',48:']',49:'\\',51:';',52:"'",53:'~',54:',',55:'.',56:'/',57:'Caps',74:'Home',75:'PgUp',76:'Del',78:'PgDn',79:'→',80:'←',81:'↓',82:'↑',83:'Num',84:'/',85:'×',86:'−',87:'+',88:'Ent',98:'0',99:'.',224:'Ctrl',225:'Shift',226:'Alt',227:'Win',229:'Shift',230:'Alt'};
  return names[u] || '';
}
function buildBoard(){
  const widths={40:2.25,42:2,43:1.5,44:6.25,49:1.5,57:1.75,98:2,224:1.25,225:2.25,226:1.25,227:1.25,229:1.75,230:1.25,0:1.25};
  layout.forEach(([u,x,y])=>{
    const b=document.createElement('button');
    b.className='key';b.textContent=keyName(u);b.title='预览 '+b.textContent;
    b.setAttribute('aria-label',b.title);b.style.left=x/410*100+'%';
    const tall=[87,88].includes(u);
    // Hive locates a tall keypad key by its lower LED.
    b.style.top=(y-(tall?9.5:0))/147*100+'%';
    b.style.width=((widths[u]||1)*19.05-2.6)/410*100+'%';b.style.height=(tall?35:16.2)/147*100+'%';
    b.onclick=()=>tap(u);$('#keys').appendChild(b);keys.push({u,x,y,b});
  });
}
function rgb(hex){return [1,3,5].map(i=>parseInt(hex.slice(i,i+2),16))}
function mix(a,b,t){return a.map((v,i)=>v+(b[i]-v)*t)}
const clamp=v=>Math.min(1,Math.max(0,v));
function tap(u){if(live)return;if(current==='mouse'){mousePreview(true);return}showSwatch=false;exampleKey=u;const key=keys.find(k=>k.u===u);pulses.push({x:key.x,y:key.y,t:performance.now()});pulses=pulses.slice(-12);animate()}
function animate(){if(!frameId)frameId=requestAnimationFrame(()=>{frameId=0;draw()})}
function draw(){
  if(!values||live)return;
  if(current==='mouse'){mousePreview(false);return}
  const now=performance.now(), speed=values.touch_speed/100, beatAge=(now-beatTime)/1000*values.music_speed/100;
  pulses=pulses.filter(p=>(now-p.t)*speed<950);
  const beat=beatAge>=0&&beatAge<1.1, dynamic=beat||pulses.length;
  const core=rgb(values.core),edge=rgb(values.edge), bx=202,by=78;
  const anchor=keys.find(k=>k.u===exampleKey);
  const stripStops=[];
  keys.forEach(({x,y,b})=>{
    const d=Math.hypot(x-bx,y-by);
    let heat=0, music=0;
    const sampleRadius=183*values.music_range/100*(.27+.68*values.music_sensitivity/100);
    if(beat && sampleRadius>0 && d<sampleRadius+8)music=clamp(1-Math.abs(d-225*beatAge)/28)*(1-beatAge/1.1);
    if(showSwatch && !dynamic && current==='music' && sampleRadius>0) music=.65*clamp(1-d/(sampleRadius+2));
    if(values.music_mode==='spectrum' && sampleRadius>0 && (beat||(current==='music'&&showSwatch))){
      const pos=clamp(x/405)*2, j=Math.min(1,Math.floor(pos));
      const samples=beat?[.95,.58,.32].map((v,i)=>v*clamp(1-Math.abs(beatAge-i*.12)*1.7)):[.72,.45,.22];
      const amp=(samples[j]+(samples[j+1]-samples[j])*(pos-j))*(.4+.6*values.music_sensitivity/100);
      music=amp*clamp((amp*values.music_range/100-(129-y)/100)*6+.45);
    }
    const spots=dynamic?pulses:current==='music'||!showSwatch?[]:[{x:anchor.x,y:anchor.y,t:now-150/speed}];
    for(const p of spots){
      const age=(now-p.t)/1000*speed;
      const radius=(46+57*(1-Math.exp(-age/.105)))*values.touch_range/100;
      const u=clamp(Math.hypot(x-p.x,y-p.y)/radius);
      heat+=(1-u)**2*(1+2*u)*(1-age/.95)**1.2;
    }
    heat=clamp(heat);
    const hot=values.warm_touch?[255,255*(.12+.8*heat**1.6),255*(.04+.42*heat**4)]:paletteAt((1-heat)*100);
    heat*=values.touch_brightness/100;
    music*=values.music_brightness/100;
    const ambient=paletteAt(clamp(d/Math.max(12,sampleRadius))*100);
    const intensity=clamp(heat+music*(1-heat))*values.brightness/100;
    const hue=heat+music>0?mix(ambient,hot,heat/(heat+music*(1-heat))):edge;
    const color=(base,t)=>'rgb('+mix(base,hue,t).map(Math.round).join(',')+')';
    b.style.background=color([42,48,60],intensity*.85);
    b.style.borderColor=color([67,76,93],intensity);
    b.style.color=intensity>.59?'#142237':'#dce3f0';
    if(Math.abs(y-anchor.y)<.2)stripStops.push(color([42,48,60],intensity*values.ambient_brightness/100)+' '+(x/410*100).toFixed(1)+'%');
  });
  $('#strip').style.background='linear-gradient(90deg,'+stripStops.join(',')+')';
  if(dynamic)animate();
}
const lampMap=JSON.parse($('#lamps').textContent);
const keyIds=lampMap.filter(l=>l.zone==='key').map(l=>l.id);
const band=lampMap.filter(l=>l.zone==='ambient').sort((a,b)=>a.x_mm-b.x_mm);
let mouseDemoTimer,mouseDemoId=0;
function mousePreview(play){
  clearTimeout(mouseDemoTimer);
  const id=++mouseDemoId;
  const active=()=>id===mouseDemoId&&!live&&current==='mouse';
  mouseDemoTimer=setTimeout(async()=>{
    if(!active())return;
    try{
      const frames=await api.preview_mouse({...values});
      if(!active())return;
      if(!play){paintFrame(frames[Math.floor(frames.length*.18)]);return}
      const start=performance.now();
      function step(){
        if(!active())return;
        const index=Math.min(frames.length-1,Math.floor((performance.now()-start)*28/1000));
        paintFrame(frames[index]);
        if(index<frames.length-1)mouseDemoTimer=setTimeout(step,1000/28);
      }
      step();
    }catch(e){if(active())message('无法试播鼠标灯效',true)}
  },play?0:100);
}
let live=true,lastSeq='',lastState='',lastRGB='';
function paintFrame(encoded){
  const bytes=encoded?atob(encoded):'';
  if(bytes&&bytes.length!==lampMap.length*3)return;
  function triplet(id){return bytes?[bytes.charCodeAt(id*3),bytes.charCodeAt(id*3+1),bytes.charCodeAt(id*3+2)]:[0,0,0]}
  keys.forEach(({b},i)=>{
    const [r,g,bl]=triplet(keyIds[i]),lit=!!(r||g||bl);
    const color='rgb('+[r,g,bl].join(',')+')';
    b.style.background=lit?color:'#252a34';b.style.borderColor=lit?color:'#414855';
    b.style.color=.2126*r+.7152*g+.0722*bl>135?'#152033':'#dce3f0';
  });
  $('#strip').style.background=bytes?'linear-gradient(90deg,'+band.map(l=>'rgb('+triplet(l.id).join(',')+') '+(100*(l.x_mm-band[0].x_mm)/(band[band.length-1].x_mm-band[0].x_mm)).toFixed(2)+'%').join(',')+')':'#20242b';
}
function switchMode(on){
  mouseDemoId++;clearTimeout(mouseDemoTimer);
  live=on;lastSeq='';lastState='';lastRGB='';pulses=[];beatTime=-10000;
  $('#live').setAttribute('aria-pressed',on);$('#demo').setAttribute('aria-pressed',!on);$('#sample').hidden=on;
  keys.forEach(({b})=>b.disabled=on);
  if(on){paintFrame('');$('#frameStatus').textContent='等待键盘确认灯光帧'}
  else {showSwatch=true;$('#frameStatus').textContent=current==='mouse'?'点击「模拟点击」试播鼠标灯效':'点击键帽或模拟节拍，在面板中试播';draw()}
}
async function readFrames(){
  if(live&&!document.hidden){
    try{
      const f=await api.frame(lastSeq);
      if(live){
        if(f.state!==lastState){
          $('#frameStatus').textContent=({live:'正在同步键区与顶部灯带',hive:'Hive 正在控制灯光',disconnected:'等待 2.4G 键盘连接',offline:'等待灯控程序发送画面'})[f.state];
          if(f.state!=='live'){paintFrame('');lastRGB=''}
          lastState=f.state;
        }
        if(f.rgb&&f.rgb!==lastRGB){paintFrame(f.rgb);lastRGB=f.rgb}
        lastSeq=f.seq;
      }
    }catch(e){if(live){lastSeq='';lastState='';lastRGB='';paintFrame('');$('#frameStatus').textContent='同步中断，正在重新连接'}}
  }
  setTimeout(readFrames,live&&!document.hidden?22:180);
}
function bindWindow(){
  async function act(action){
    if(action==='close'){
      if(!await waitForSave()){message('请等设置保存后再关闭',true);return}
    }
    await api.window_action(action);
  }
  document.querySelectorAll('[data-win]').forEach(b=>b.onclick=()=>act(b.dataset.win));
  $('#dragbar').ondblclick=()=>act('maximize');
  for(const side of ['left','right','top','bottom','bottom-left','bottom-right','top-left','top-right']){
    const e=document.createElement('div');e.className='edge-grip '+side+(side.includes('-')?' corner':'');e.onpointerdown=()=>act(side);document.body.append(e);
  }
}

function setRunning(on){
  $('#service').classList.toggle('online',on);$('#service').disabled=on;$('#serviceText').textContent=on?'灯控运行中':'灯控已停止 · 点击启动';
}
function bindStartup(){
  const toggle=$('#startupToggle'),settings=$('#startupSettings');
  const labels={on:'已开启',off:'已关闭',blocked:'Windows 已禁用',repair:'启动项需要修复',unavailable:'未找到灯控程序',error:'读取失败'};
  let status='off',revision=0,writing=false,reading=false;
  function display(value){
    status=value;
    toggle.setAttribute('aria-checked',String(value==='on'));
    toggle.disabled=writing||['unavailable','blocked','error'].includes(value);
    $('#startupText').textContent=labels[value];
    settings.hidden=value!=='blocked';
  }
  async function refresh(){
    if(writing||reading||document.hidden)return;
    const version=revision;
    reading=true;
    try{
      const current=await api.startup();
      if(version===revision)display(current);
    }catch(e){if(version===revision)display('error')}
    finally{reading=false}
  }
  toggle.onclick=async()=>{
    const enable=status!=='on';
    writing=true;revision++;toggle.disabled=true;
    try{
      const current=await api.set_startup(enable);
      writing=false;display(current);
      if(current==='blocked')message('请在 Windows 启动设置中启用 MADE90');
    }catch(e){
      writing=false;message('更改自启动失败，请检查启动文件夹权限',true);
      display('error');await refresh();
    }
  };
  settings.onclick=()=>api.open_startup_settings().catch(()=>message('请打开 Windows 设置 → 应用 → 启动',true));
  window.addEventListener('focus',refresh);
  document.addEventListener('visibilitychange',refresh);
  setInterval(refresh,8000);
  refresh();
}
async function init(){
  api=window.pywebview.api;
  try{
    const state=await api.state();({values,defaults,limits}=state);
    setRunning(state.running);buildBoard();render();switchMode(true);bindWindow();bindStartup();readFrames();message('已读取设置');
    document.querySelectorAll('.nav').forEach(b=>b.onclick=()=>{if(current===b.dataset.page)return;current=b.dataset.page;render();if(!live)switchMode(false);$('main').scrollTop=0});
    $('#live').onclick=()=>switchMode(true);$('#demo').onclick=()=>switchMode(false);
    $('#sample').onclick=()=>{if(current==='mouse'){mousePreview(true);return}showSwatch=false;beatTime=performance.now();animate()};
    $('#service').onclick=async()=>{try{await api.start_renderer();setTimeout(async()=>setRunning(await api.running()),1200)}catch(e){message('未能启动灯控程序',true)}};
    $('#reset').onclick=()=>$('#confirm').showModal();$('#cancel').onclick=()=>$('#confirm').close();
    $('#applyReset').onclick=()=>{update({...defaults});$('#confirm').close()};
    let refreshing=false;
    setInterval(async()=>{
      if(refreshing)return;
      refreshing=true;
      const before=revision, busy=applyingProfile||saving||Object.keys(pending).length;
      try{
        const state=await api.state();
        setRunning(state.running);
        if(busy||before!==revision||applyingProfile||saving||Object.keys(pending).length)return;
        if(document.querySelector('#stopHex:focus,#stopPos:focus,input:active,.ramp-mark:active'))return;
        if(JSON.stringify(values)!==JSON.stringify(state.values)){values=state.values;syncControls();draw()}
      }catch(e){message('面板连接已中断',true)}
      finally{refreshing=false}
    },3500);
  }catch(e){message('无法载入设置，请重新打开面板',true)}
}
window.addEventListener('pywebviewready',init,{once:true});
})();
