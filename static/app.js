(function(){
  var d=document.getElementById('drawer'),s=document.getElementById('scrim'),
      m=document.getElementById('menu-btn'),c=document.getElementById('close-btn'),
      mb=document.getElementById('more-btn');
  if(!d)return;
  function set(o){d.classList.toggle('open',o);s.classList.toggle('open',o);}
  if(m)m.addEventListener('click',function(){set(!d.classList.contains('open'));});
  if(mb)mb.addEventListener('click',function(){set(true);});
  if(c)c.addEventListener('click',function(){set(false);});
  if(s)s.addEventListener('click',function(){set(false);});
  document.addEventListener('keydown',function(e){if(e.key==='Escape')set(false);});
  var p=location.pathname;
  document.querySelectorAll('.drawer a,.tabbar a').forEach(function(a){
    var h=a.getAttribute('href');
    if(h&&h!=='/'&&(p===h||p.indexOf(h+'/')===0))a.classList.add('on');
  });

  /* 复制地址 */
  document.addEventListener('click',function(e){
    var n=e.target;
    while(n&&n!==document.body&&!(n.getAttribute&&n.getAttribute('data-copy')))n=n.parentNode;
    if(!n||n===document.body||!n.getAttribute||!n.getAttribute('data-copy'))return;
    var t=n.getAttribute('data-copy'),old=n.textContent;
    function done(){n.textContent=document.body.getAttribute('data-copied')||'已复制';setTimeout(function(){n.textContent=old;},1200);}
    function fb(){var ta=document.createElement('textarea');ta.value=t;
      ta.style.position='fixed';ta.style.left='-9999px';document.body.appendChild(ta);
      ta.select();try{document.execCommand('copy');}catch(err){}
      document.body.removeChild(ta);done();}
    if(navigator.clipboard&&navigator.clipboard.writeText){
      navigator.clipboard.writeText(t).then(done,fb);
    }else fb();
  });

  /* 列表左滑：归档 / 删除 */
  var W0=150;
  document.querySelectorAll('ul.msg li.swipe').forEach(function(li){
    var row=li.querySelector('.row');if(!row)return;
    var acts=li.querySelector('.acts');
    var W=(acts&&acts.offsetWidth)?acts.offsetWidth:W0;
    var sx=0,sy=0,dx=0,moved=false;
    row.addEventListener('touchstart',function(e){
      var t=e.touches[0];sx=t.clientX;sy=t.clientY;dx=0;moved=false;
      row.style.transition='none';
    },{passive:true});
    row.addEventListener('touchmove',function(e){
      var t=e.touches[0];dx=t.clientX-sx;var dy=t.clientY-sy;
      if(Math.abs(dx)<10||Math.abs(dx)<Math.abs(dy))return;
      moved=true;e.preventDefault();
      var base=li.classList.contains('open')?-W:0;
      var x=Math.max(-W,Math.min(0,base+dx));
      row.style.transform='translateX('+x+'px)';
    },{passive:false});
    row.addEventListener('touchend',function(){
      if(!moved){row.style.transition='';return;}
      row.style.transition='';
      var open=li.classList.contains('open')?(dx<60):(dx<-60);
      document.querySelectorAll('ul.msg li.swipe.open').forEach(function(o){
        if(o!==li){o.classList.remove('open');var r=o.querySelector('.row');if(r)r.style.transform='';}
      });
      li.classList.toggle('open',open);
      row.style.transform=open?'translateX(-'+W+'px)':'';
    });
    row.addEventListener('click',function(e){if(moved){e.preventDefault();moved=false;}});
  });

  /* 确认表单：使用 data-confirm，避免内联事件处理器 */
  document.addEventListener('submit',function(e){
    var f=e.target;
    if(!f||!f.getAttribute||!f.hasAttribute('data-confirm'))return;
    var msg=f.getAttribute('data-confirm')||'';
    if(msg&&!window.confirm(msg))e.preventDefault();
  },true);
})();
