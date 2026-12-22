/* Unlock IQ — site.js v3.0 (no tracking, no cookies) */
(function () {
  var t = document.querySelector(".nav-toggle"), l = document.querySelector(".nav-links");
  if (t && l) t.addEventListener("click", function () {
    var open = l.classList.toggle("open"); t.setAttribute("aria-expanded", open ? "true" : "false");
  });
  document.querySelectorAll(".sub-toggle").forEach(function (b) {
    b.setAttribute("aria-expanded", "false");
    b.addEventListener("click", function () {
      var open = b.parentElement.classList.toggle("open"); b.setAttribute("aria-expanded", open ? "true" : "false");
    });
  });

  var box = document.getElementById("tryq"); if (!box) return;
  var Q = {
    "1": [{ q: "Meera is counting her marbles: 17, 18, 19 … Which number will she say next?", o: ["18", "20", "21", "29"], a: 1, e: "The number that comes just after 19 is 20." },
          { q: "Riya has 3 red balloons and 4 blue balloons. How many balloons does she have in all?", o: ["6", "7", "8", "1"], a: 1, e: "3 + 4 = 7, so Riya has 7 balloons." }],
    "2": [{ q: "A school library has 48 storybooks. It buys 27 more. How many storybooks does the library have now?", o: ["65", "75", "74", "85"], a: 1, e: "48 + 27 = 75 storybooks." },
          { q: "A cricket match lasts for 2 hours. For how many minutes does the match last?", o: ["60", "100", "120", "200"], a: 2, e: "1 hour has 60 minutes, so 2 hours have 120 minutes." }],
    "3": [{ q: "Aarav has 24 laddoos. He puts an equal number of laddoos into each of 4 boxes. How many laddoos are there in each box?", o: ["4", "6", "8", "12"], a: 1, e: "24 ÷ 4 = 6, so each box has 6 laddoos." },
          { q: "Which of these numbers is an even number?", o: ["37", "53", "68", "91"], a: 2, e: "A number that ends in 0, 2, 4, 6 or 8 is even. 68 ends in 8." }],
    "4": [{ q: "The perimeter of a square park is 36 metres. What is the length of one side of the park?", o: ["6 m", "8 m", "9 m", "12 m"], a: 2, e: "A square has 4 equal sides, so one side is 36 ÷ 4 = 9 m." },
          { q: "One box holds 8 pencils. How many pencils are there in 7 such boxes?", o: ["54", "56", "64", "48"], a: 1, e: "7 × 8 = 56 pencils." }],
    "5": [{ q: "Which of these fractions is greater than one half?", o: ["2/5", "3/8", "5/9", "4/10"], a: 2, e: "Half of 9 is 4.5. Since 5 is more than 4.5, 5/9 is greater than 1/2." },
          { q: "A train leaves the station at 9:40 a.m. and reaches Mumbai at 11:15 a.m. How long does the journey take?", o: ["1 h 25 min", "1 h 35 min", "1 h 45 min", "2 h 15 min"], a: 1, e: "9:40 to 10:40 is 1 hour, and 10:40 to 11:15 is 35 minutes." }],
    "6": [{ q: "One bell rings every 6 minutes and another bell rings every 8 minutes. They ring together at 10:00 a.m. After how many minutes will they ring together again?", o: ["12", "16", "24", "48"], a: 2, e: "The LCM of 6 and 8 is 24, so they ring together again after 24 minutes." },
          { q: "When 9 is added to a number, the answer is 21. What is the number?", o: ["11", "12", "13", "30"], a: 1, e: "21 − 9 = 12." }],
    "7": [{ q: "What is the value of (−3) × (−4) + (−5)?", o: ["7", "−7", "17", "−17"], a: 0, e: "(−3) × (−4) = 12, and 12 + (−5) = 7." },
          { q: "A shirt costs ₹250. The shop gives a discount of 20%. How much money does the buyer save?", o: ["₹25", "₹40", "₹50", "₹75"], a: 2, e: "20% of 250 = 250 × 20 ÷ 100 = ₹50." }],
    "8": [{ q: "A square garden has an area of 1,764 square metres. What is the length of one side of the garden?", o: ["38 m", "42 m", "44 m", "48 m"], a: 1, e: "42 × 42 = 1,764, so each side is 42 m." },
          { q: "Three times a number, minus 7, is equal to 11. What is the number?", o: ["4", "5", "6", "18"], a: 2, e: "3x − 7 = 11, so 3x = 18 and x = 6." }],
    "9": [{ q: "Which of these numbers is irrational?", o: ["√49", "0.75", "√2", "22/7"], a: 2, e: "√2 cannot be written as a fraction of two whole numbers. The others can: √49 = 7, 0.75 = 3/4, and 22/7 is already a fraction." },
          { q: "What is the sum of the interior angles of a hexagon?", o: ["540°", "720°", "900°", "1080°"], a: 1, e: "Sum of interior angles = (n − 2) × 180° = (6 − 2) × 180° = 720°." }],
    "10": [{ q: "What are the roots of the equation x² − 5x + 6 = 0?", o: ["1 and 6", "2 and 3", "−2 and −3", "5 and 6"], a: 1, e: "x² − 5x + 6 = (x − 2)(x − 3), so x = 2 or x = 3." },
           { q: "What is the value of sin 30° + cos 60°?", o: ["0", "1/2", "1", "√3"], a: 2, e: "sin 30° = 1/2 and cos 60° = 1/2, so the sum is 1." }],
    "11": [{ q: "How many different 3-letter arrangements can be made from the letters of the word MATH if no letter is repeated?", o: ["12", "24", "48", "64"], a: 1, e: "4 × 3 × 2 = 24 arrangements." },
           { q: "In an arithmetic progression, the 5th term is 17 and the 9th term is 29. What is the common difference?", o: ["2", "3", "4", "6"], a: 1, e: "From the 5th term to the 9th term, the common difference is added 4 times: 29 − 17 = 12, so d = 12 ÷ 4 = 3." }]
  };
  var sel = box.querySelector("select"), qEl = box.querySelector(".tryq-q"), oEl = box.querySelector(".tryq-opts"),
      fb = box.querySelector(".tryq-fb"), nxt = box.querySelector(".tryq-next button"), idx = 0, answered = false;
  function render() {
    var arr = Q[sel.value], item = arr[idx % arr.length]; answered = false;
    qEl.textContent = item.q; oEl.innerHTML = ""; fb.innerHTML = "";
    item.o.forEach(function (txt, i) {
      var b = document.createElement("button"); b.type = "button"; b.textContent = String.fromCharCode(65 + i) + ".  " + txt;
      b.addEventListener("click", function () {
        if (answered) return; answered = true;
        var ok = i === item.a; b.classList.add(ok ? "right" : "wrong");
        if (!ok) oEl.children[item.a].classList.add("right");
        fb.innerHTML = (ok ? "<b>Correct!</b> " : "<b>Not quite.</b> ") + item.e;
      });
      oEl.appendChild(b);
    });
  }
  sel.addEventListener("change", function () { idx = 0; render(); });
  nxt.addEventListener("click", function () { idx++; render(); });
  render();
})();

(function(){
  var box=document.getElementById('sbox'), res=document.getElementById('sres'); if(!box) return;
  var idx=null;
  function load(cb){ if(idx) return cb(); fetch('/search-index.json').then(function(r){return r.json()}).then(function(j){idx=j;cb()}); }
  function score(doc,q){ var t=doc.t.toLowerCase(), b=doc.b.toLowerCase(), s=0; q.forEach(function(w){ if(t.indexOf(w)>-1) s+=5; if(b.indexOf(w)>-1) s+=1; }); return s; }
  function run(){ var q=box.value.trim().toLowerCase().split(/\s+/).filter(Boolean); if(!q.length){res.innerHTML='';res.style.display='none';return;}
    load(function(){ var hits=idx.map(function(d){return [score(d,q),d]}).filter(function(x){return x[0]>0}).sort(function(a,b){return b[0]-a[0]}).slice(0,8);
      if(!hits.length){res.innerHTML='<div class="sr-none">No results</div>';res.style.display='block';return;}
      res.innerHTML=hits.map(function(x){var d=x[1];return '<a href="'+d.u+'"><b>'+d.t+'</b><span>'+d.s+'</span></a>'}).join(''); res.style.display='block'; });
  }
  var t; box.addEventListener('input',function(){clearTimeout(t);t=setTimeout(run,120)});
  box.addEventListener('focus',run); document.addEventListener('click',function(e){ if(!e.target.closest('.search')) res.style.display='none'; });
  box.addEventListener('keydown',function(e){ if(e.key==='Escape'){res.style.display='none';box.blur();} });
})();

/* Registration countdown: normal fee until 31 Mar 2027 23:59:59 IST, then ₹50 late fee (registrations stay open). */
(function(){
  if(document.querySelector('.regcd')||/^\/registered\//.test(location.pathname)) return;
  var hdr=document.querySelector('header.header'); if(!hdr) return;
  var END=Date.parse("2027-03-31T23:59:59+05:30"), REG="https://www.aryabhattamathsolympiad.com/student-registration";
  var css=".regcd{background:linear-gradient(100deg,#1E1B4B,#4C1188 55%,#7A1FA2);color:#fff;font-family:inherit}"+
  ".regcd .wrap{display:flex;align-items:center;justify-content:center;gap:22px;padding:14px 16px;flex-wrap:wrap}"+
  ".regcd .rc-t{font-weight:800;font-size:1.22rem;line-height:1.2;text-align:center}.regcd .rc-t small{display:block;font-weight:500;font-size:.86rem;opacity:.9;margin-top:2px}"+
  ".regcd .rc-c{display:flex;gap:8px}.regcd .rc-c div{background:#FFC233;color:#1E1B4B;border-radius:10px;min-width:62px;padding:5px 6px;text-align:center;font-weight:800;font-size:1.75rem;line-height:1}"+
  ".regcd .rc-c small{display:block;font-size:.62rem;font-weight:700;letter-spacing:.08em;margin-top:3px}"+
  ".regcd a.rc-b{background:#FF6B35;color:#fff;font-weight:800;padding:12px 24px;border-radius:999px;text-decoration:none;font-size:1.05rem;white-space:nowrap;box-shadow:0 4px 14px rgba(0,0,0,.25)}"+
  ".regcd.late{background:linear-gradient(100deg,#7F1D1D,#B91C1C)}.regcd.late .rc-t{font-size:1.3rem}"+
  "@media(max-width:700px){.regcd .wrap{gap:10px;padding:10px 12px}.regcd .rc-t{font-size:1rem;width:100%}.regcd .rc-c div{min-width:50px;font-size:1.35rem}.regcd a.rc-b{padding:10px 16px;font-size:.95rem}}";
  var st=document.createElement('style'); st.textContent=css; document.head.appendChild(st);
  var el=document.createElement('div'); el.className='regcd'; el.setAttribute('role','region'); el.setAttribute('aria-label','Registration deadline');
  hdr.parentNode.insertBefore(el, hdr.nextSibling);
  function p(n){return (n<10?'0':'')+n}
  function tick(){
    var d=END-Date.now();
    if(d<=0){
      el.className='regcd late';
      el.innerHTML='<div class="wrap"><div class="rc-t">Late registration is open<small>Register now with a ₹50 late fee — AMO · REAL · RMQ 2026-27</small></div><a class="rc-b" href="'+REG+'" rel="noopener">Register now →</a></div>';
      return false;
    }
    var s=Math.floor(d/1000), D=Math.floor(s/86400), H=Math.floor(s%86400/3600), M=Math.floor(s%3600/60), S=s%60;
    el.innerHTML='<div class="wrap"><div class="rc-t">Olympiads 2026&#8209;27: register before 31&nbsp;March<small>AMO · REAL · RMQ · ₹50 late fee after the deadline</small></div>'+
      '<div class="rc-c" aria-live="off"><div>'+D+'<small>DAYS</small></div><div>'+p(H)+'<small>HRS</small></div><div>'+p(M)+'<small>MIN</small></div><div>'+p(S)+'<small>SEC</small></div></div>'+
      '<a class="rc-b" href="'+REG+'" rel="noopener">Register now →</a></div>';
    return true;
  }
  if(tick()){ var iv=setInterval(function(){ if(!tick()) clearInterval(iv); },1000); }
})();


/* Parent reviews (approved in the store admin) — shown only when at least one review is approved. */
(function(){
  var box=document.getElementById('parent-reviews'); if(!box||!window.fetch) return;
  fetch('https://papers.unlockiqinstitute.com/reviews.json?limit=9').then(function(r){return r.ok?r.json():null}).then(function(j){
    if(!j||!j.reviews||!j.reviews.length) return;
    var st=document.createElement('style'); st.textContent=".pr-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:16px;margin-top:14px;align-items:start}"+
      ".pr{background:#fff;border:1px solid #E7E2F0;border-radius:18px;padding:18px;display:flex;flex-direction:column;gap:10px}.pr img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:12px}"+
      ".pr .s{color:#F5A400;font-size:1.15rem;letter-spacing:2px}.pr .s i{color:#DDD;font-style:normal}.pr p{margin:0;line-height:1.55}.pr .w{font-size:.88rem;color:#4B525C}"+
      ".pr .v{display:inline-block;background:#E6F4F1;color:#0F766E;border-radius:99px;padding:1px 9px;font-size:.75rem;font-weight:700;margin-left:6px}";
    document.head.appendChild(st);
    function esc(t){var d=document.createElement('div');d.textContent=t==null?'':String(t);return d.innerHTML}
    document.getElementById('pr-sum').textContent=j.count+' review'+(j.count>1?'s':'')+' · average '+j.average+' ★ — real parents, checked by our team.';
    document.getElementById('pr-list').innerHTML=j.reviews.map(function(r){
      return '<div class="pr">'+(r.photo?'<img loading="lazy" src="'+esc(r.photo)+'" alt="'+esc(r.child)+' with Unlock IQ material">':'')+
        '<div class="s">'+'★'.repeat(r.rating)+'<i>'+'★'.repeat(5-r.rating)+'</i></div><p>“'+esc(r.text)+'”</p>'+
        '<div class="w"><b>'+esc(r.child)+'</b> · Class '+esc(r['class'])+' · '+esc(r.city)+(r.verified?'<span class="v">✓ Verified buyer</span>':'')+'<br>'+esc(r.product)+'</div></div>';
    }).join('');
    box.hidden=false;
  }).catch(function(){});
})();

/* Free Olympiad Readiness Test pop-up: appears after 8 s or 35% scroll, once every 3 days per visitor. */
(function(){
  if(/^\/(registered|ganit-diwas)\//.test(location.pathname)) return;
  var GD=Date.now()<Date.parse('2026-12-22T23:59:59+05:30');   // Ganit Diwas pop-up until the challenge closes, then the readiness test again
  if(GD) return;   // the centred Ganit Diwas pop-up (below) runs instead
  var KEY=GD?'uiq_gd_popup':'uiq_rt_popup', DAYS=GD?2:3;
  try{ var t=+localStorage.getItem(KEY)||0; if(Date.now()-t < DAYS*864e5) return; }catch(e){}
  var URL=GD?'/ganit-diwas/':'https://papers.unlockiqinstitute.com/test?src=popup', shown=false;
  var css=".rtp{position:fixed;left:20px;bottom:20px;z-index:80;width:360px;max-width:calc(100vw - 32px);background:#fff;border-radius:20px;box-shadow:0 18px 50px rgba(30,27,75,.35);overflow:hidden;transform:translateY(140%);transition:transform .45s cubic-bezier(.2,.9,.3,1.2);font-family:inherit}"+
  ".rtp.in{transform:none}.rtp .hd{background:linear-gradient(120deg,#1E1B4B,#7A1FA2);color:#fff;padding:16px 18px 14px;position:relative}"+
  ".rtp .tg{display:inline-block;background:#FFC233;color:#1E1B4B;font-weight:800;font-size:.72rem;letter-spacing:.08em;padding:3px 10px;border-radius:99px}"+
  ".rtp h3{color:#fff;margin:.45em 0 .1em;font-size:1.25rem;line-height:1.2}.rtp h3 b{background:#FFC233;color:#1E1B4B;padding:0 6px;border-radius:6px}"+
  ".rtp .x{position:absolute;top:8px;right:10px;background:none;border:0;color:#fff;font-size:1.5rem;line-height:1;cursor:pointer;opacity:.85;padding:4px 8px}"+
  ".rtp .bd{padding:14px 18px 18px}.rtp ul{margin:0 0 12px;padding:0;list-style:none;font-size:.93rem;color:#333}.rtp li{margin:4px 0}"+
  ".rtp a.go{display:block;text-align:center;background:#FF6B35;color:#fff;font-weight:800;text-decoration:none;padding:12px;border-radius:999px}"+
  ".rtp .sm{display:block;text-align:center;margin-top:8px;font-size:.8rem;color:#666;background:none;border:0;cursor:pointer;width:100%}"+
  "@media(max-width:600px){.rtp{left:12px;right:12px;bottom:12px;width:auto}}";
  function show(){
    if(shown) return; shown=true;
    var st=document.createElement('style'); st.textContent=css; document.head.appendChild(st);
    var d=document.createElement('div'); d.className='rtp'; d.setAttribute('role','dialog'); d.setAttribute('aria-label','Free Olympiad Readiness Test');
    if(GD){ d.innerHTML='<div class="hd"><span class="tg">22 DEC · NATIONAL MATHEMATICS DAY</span><button class="x" aria-label="Close">×</button>'+
      '<h3>Join the <b>Ganit Diwas 22 Challenge</b></h3></div>'+
      '<div class="bd"><ul><li>🧮 Solve 22 sums on Ramanujan\'s birthday</li><li>⏰ 22 December · 8 AM – 11:59 PM · join any time</li><li>🏅 E-certificate · live leaderboard · free</li></ul>'+
      '<a class="go" href="'+URL+'">Register free →</a><button class="sm">Maybe later</button></div>'; }
    else d.innerHTML='<div class="hd"><span class="tg">FREE · CLASSES 1–11</span><button class="x" aria-label="Close">×</button>'+
      '<h3>How ready is your child? Take the <b>Olympiad Readiness Test</b></h3></div>'+
      '<div class="bd"><ul><li>✅ 15 questions · 15 minutes · maths + reasoning</li><li>✅ Instant score and topic-by-topic report</li><li>✅ A fresh question set every attempt</li></ul>'+
      '<a class="go" href="'+URL+'">Start the free test →</a><button class="sm">Maybe later</button></div>';
    document.body.appendChild(d);
    requestAnimationFrame(function(){ requestAnimationFrame(function(){ d.classList.add('in'); }); });
    function close(){ d.classList.remove('in'); try{localStorage.setItem(KEY,String(Date.now()));}catch(e){} setTimeout(function(){d.remove();},500); }
    d.querySelector('.x').onclick=close; d.querySelector('.sm').onclick=close;
    d.querySelector('.go').addEventListener('click',function(){ try{localStorage.setItem(KEY,String(Date.now()+30*864e5));}catch(e){} });
  }
  setTimeout(show,8000);
  window.addEventListener('scroll',function(){ var h=document.documentElement; if(h.scrollTop/(h.scrollHeight-h.clientHeight||1)>0.35) show(); },{passive:true});
})();

/* Layout polish (Dec 2026): compact countdown on phones, hero stat chips, tighter hero gap, round WhatsApp button on phones,
   and "Show more" for the less-visited sections of the Books page on phones. */
(function(){
  var css=
  ".hero-facts.chips{gap:8px}.hero-facts.chips span{background:#fff;border:1px solid var(--line,#E7E2F0);border-radius:999px;padding:6px 12px;font-size:.88rem;white-space:nowrap}"+
  ".hero{padding-bottom:28px}.hero + .section{padding-top:36px}"+
  "@media(max-width:700px){"+
    ".regcd .wrap{flex-wrap:nowrap;gap:8px;padding:8px 12px;justify-content:space-between}"+
    ".regcd .rc-t{width:auto;font-size:.82rem;text-align:left;line-height:1.2}.regcd .rc-t small{display:none}"+
    ".regcd .rc-c{gap:4px}.regcd .rc-c div{min-width:34px;font-size:.95rem;padding:4px 3px;border-radius:7px}.regcd .rc-c small{font-size:.5rem;margin-top:1px}"+
    ".regcd .rc-c div:last-child{display:none}"+
    ".regcd a.rc-b{padding:8px 12px;font-size:.82rem}"+
    ".regcd.late .rc-t{font-size:.9rem}"+
    ".hero-facts.chips span{font-size:.8rem;padding:5px 10px}"+
    ".wa{width:54px;height:54px;padding:0;border-radius:50%;font-size:0;display:flex;align-items:center;justify-content:center}"+
    ".wa::before{content:'';width:28px;height:28px;background:no-repeat center/contain url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='%23fff'%3E%3Cpath d='M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2zm0 18.2a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2zm4.5-6.1c-.2-.1-1.5-.7-1.7-.8s-.4-.1-.6.1-.7.8-.8 1-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.2-.4.2-.4.7-1.3.1-.2 0-.3 0-.4l-.8-1.8c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9 2.2 5.2 5.2 0 0 0 1.1 2.7 11.9 11.9 0 0 0 4.6 4c1.7.7 2.4.8 3.2.7a2.8 2.8 0 0 0 1.8-1.3 2.3 2.3 0 0 0 .2-1.3c-.1-.1-.3-.2-.5-.3z'/%3E%3C/svg%3E\")}"+
    ".more-hidden{display:none}"+
    ".more-btn{display:block;margin:28px auto 40px;width:calc(100% - 32px);max-width:420px;font:inherit;font-weight:700;background:#fff;border:2px solid #0F766E;color:#0F766E;border-radius:999px;padding:12px 22px;cursor:pointer}"+
  "}"+
  "@media(min-width:701px){.more-btn{display:none}}";
  var st=document.createElement('style'); st.textContent=css; document.head.appendChild(st);
  // Books page: on phones, fold Free downloads + Bookmarks behind one button (opens automatically if linked to directly)
  if(/^\/books\/?$/.test(location.pathname)){
    var secs=['free','bookmarks'].map(function(id){return document.getElementById(id)}).filter(Boolean);
    if(!secs.length) return;
    var want=secs.some(function(s){return location.hash==='#'+s.id});
    if(!want){
      secs.forEach(function(s){s.classList.add('more-hidden')});
      var b=document.createElement('button'); b.type='button'; b.className='more-btn'; b.textContent='Show more: free downloads & bookmarks';
      secs[0].parentNode.insertBefore(b,secs[0]);
      b.onclick=function(){ secs.forEach(function(s){s.classList.remove('more-hidden')}); b.remove(); };
      window.addEventListener('hashchange',function(){ if(secs.some(function(s){return location.hash==='#'+s.id})) b.onclick(); });
    }
  }
})();


/* Ganit Diwas centred pop-up with Ramanujan's portrait — until 22 Dec 2026, 8 PM IST. Once per 2 days (every 3 h on the day). */
(function(){
  var END=Date.parse('2026-12-22T23:59:59+05:30'), START=Date.parse('2026-12-22T08:00:00+05:30');
  if(Date.now()>END || /^\/(registered|ganit-diwas)\//.test(location.pathname)) return;
  var live=Date.now()>=START, KEY='uiq_gd_modal', GAP=live?3*3600e3:2*864e5;
  if(live) return;   // on the day, the big Live Scoreboard banner (below) takes over
  try{ if(Date.now()-(+localStorage.getItem(KEY)||0) < GAP) return; }catch(e){}
  var css=".gdm-o{position:fixed;inset:0;z-index:90;background:rgba(20,16,50,.62);display:flex;align-items:center;justify-content:center;padding:16px;opacity:0;transition:opacity .3s}"+
  ".gdm-o.in{opacity:1}.gdm{position:relative;display:flex;width:640px;max-width:100%;max-height:calc(100vh - 32px);overflow:auto;background:#FFFBF2;border-radius:24px;box-shadow:0 24px 70px rgba(0,0,0,.45);transform:scale(.92);transition:transform .35s cubic-bezier(.2,.9,.3,1.2);font-family:inherit}"+
  ".gdm-o.in .gdm{transform:none}.gdm-p{flex:0 0 230px;background:#1E1B4B;position:relative}.gdm-p picture{position:absolute;inset:0;display:block}.gdm-p img{display:block;width:100%;height:100%;object-fit:cover;object-position:50% 30%;filter:grayscale(1) contrast(1.05)}"+
  ".gdm-p span{position:absolute;left:0;right:0;bottom:0;padding:26px 12px 10px;background:linear-gradient(transparent,rgba(20,16,50,.92));color:#fff;font-size:.78rem;text-align:center;line-height:1.35}.gdm-p span b{display:block;font-size:.95rem;color:#FFC233}"+
  ".gdm-b{padding:24px 24px 20px;flex:1}.gdm-k{display:inline-block;background:#4C1188;color:#FFC233;font-weight:800;font-size:.72rem;letter-spacing:.08em;padding:4px 11px;border-radius:99px}"+
  ".gdm h3{margin:.5em 0 .25em;font-size:1.6rem;line-height:1.15;color:#1E1B4B}.gdm h3 em{font-style:normal;color:#B45309}.gdm p{margin:0 0 10px;color:#333;font-size:.98rem}"+
  ".gdm ul{list-style:none;margin:0 0 16px;padding:0;font-size:.94rem;color:#333}.gdm li{margin:5px 0}"+
  ".gdm a.go{display:block;text-align:center;background:#FF6B35;color:#fff;font-weight:800;text-decoration:none;padding:13px;border-radius:999px;font-size:1.05rem;box-shadow:0 6px 16px rgba(255,107,53,.35)}"+
  ".gdm .sm{display:block;margin:10px auto 0;background:none;border:0;color:#666;font-size:.85rem;cursor:pointer}"+
  ".gdm .x{position:absolute;top:8px;right:10px;width:36px;height:36px;border-radius:50%;border:0;background:rgba(255,255,255,.9);font-size:1.4rem;line-height:1;cursor:pointer;color:#1E1B4B;z-index:2}"+
  "@media(max-width:600px){.gdm{flex-direction:column;border-radius:20px}.gdm-p{flex:none;height:250px}.gdm-p img{object-position:50% 26%}.gdm-p span{display:none}.gdm-b{padding:18px 18px 16px}.gdm h3{font-size:1.35rem}}";
  function show(){
    var st=document.createElement('style'); st.textContent=css; document.head.appendChild(st);
    var o=document.createElement('div'); o.className='gdm-o';
    o.innerHTML='<div class="gdm" role="dialog" aria-modal="true" aria-label="Ganit Diwas 22 Challenge"><button class="x" aria-label="Close">×</button>'+
      '<div class="gdm-p"><picture><source srcset="/assets/img/web/ramanujan.webp" type="image/webp"><img src="/assets/img/web/ramanujan.jpg" alt="Srinivasa Ramanujan"></picture>'+
      '<span><b>Srinivasa Ramanujan</b>22 December 1887 – 1920</span></div>'+
      '<div class="gdm-b"><span class="gdm-k">'+(live?'LIVE NOW · TILL 11:59 PM TONIGHT':'22 DECEMBER · NATIONAL MATHEMATICS DAY')+'</span>'+
      '<h3>Ganit Diwas <em>22 Challenge</em></h3><p>Celebrate <b>Srinivasa Ramanujan</b>\'s birthday by solving maths!</p>'+
      '<ul><li>🧮 Solve at least <b>22 sums</b> online — any device</li><li>⏰ <b>22 Dec · 8 AM – 11:59 PM</b> · join any time</li><li>🏅 E-certificate &amp; live leaderboard</li><li>👫 Team up with friends in a Ganit Gang</li><li>🆓 <b>Free</b> for Classes 1–11</li></ul>'+
      '<a class="go" href="'+(live?'https://papers.unlockiqinstitute.com/ganit?src=popup':'/ganit-diwas/')+'">'+(live?'Start solving →':'Register free →')+'</a><button class="sm">Maybe later</button></div></div>';
    document.body.appendChild(o);
    requestAnimationFrame(function(){ requestAnimationFrame(function(){ o.classList.add('in'); }); });
    function close(){ o.classList.remove('in'); try{localStorage.setItem(KEY,String(Date.now()));}catch(e){} document.removeEventListener('keydown',esc); setTimeout(function(){o.remove();},320); }
    function esc(e){ if(e.key==='Escape') close(); }
    o.querySelector('.x').onclick=close; o.querySelector('.sm').onclick=close; o.addEventListener('click',function(e){ if(e.target===o) close(); });
    document.addEventListener('keydown',esc);
    o.querySelector('.go').addEventListener('click',function(){ try{localStorage.setItem(KEY,String(Date.now()+30*864e5));}catch(e){} });
  }
  setTimeout(show, 4000);
})();

/* Ganit Diwas LIVE SCOREBOARD banner — 22 Dec 8 AM → 31 Dec. Big, under the header, every page except the Ganit page itself.
   During the challenge: live totals + top 3 + register link. After 8 PM: "Final scoreboard", no register link. */
(function(){
  var START=Date.parse('2026-12-22T08:00:00+05:30'), END=Date.parse('2026-12-22T23:59:59+05:30'), HIDE=Date.parse('2026-12-31T23:59:59+05:30'), t=Date.now();
  if(t<START || t>HIDE || /^\/(registered|live-events)\//.test(location.pathname)) return;
  var hdr=document.querySelector('header.header'); if(!hdr) return;
  var live=t<END, S='https://papers.unlockiqinstitute.com';
  var css=".gsb{background:linear-gradient(120deg,#1E1B4B 0%,#4C1188 55%,#7A1FA2 80%,#B45309 100%);color:#fff;position:relative;overflow:hidden;border-bottom:18px solid #FFFBF5}"+
  ".gsb:before{content:'';position:absolute;inset:0;background-image:radial-gradient(rgba(255,255,255,.07) 2px,transparent 2px);background-size:28px 28px}"+
  ".gsb-in{position:relative;max-width:1180px;margin:0 auto;padding:22px 20px 18px;display:flex;gap:26px;align-items:center}"+
  ".gsb-ph{flex:0 0 150px;height:150px;border-radius:50%;overflow:hidden;border:5px solid #FFC233;box-shadow:0 10px 30px rgba(0,0,0,.4)}"+
  ".gsb-ph img{width:100%;height:100%;object-fit:cover;object-position:50% 22%;filter:grayscale(1) contrast(1.06);display:block}"+
  ".gsb-m{flex:1;min-width:0}.gsb-k{display:inline-flex;align-items:center;gap:8px;background:#FFC233;color:#1E1B4B;font-weight:800;font-size:.8rem;letter-spacing:.08em;padding:5px 12px;border-radius:99px}"+
  ".gsb-k.fl{background:#DC2626;color:#fff;border:2px solid #FFD21F;font-size:.95rem;animation:gsbf 1s steps(1,end) infinite}.gsb-k.fl i{background:#FFD21F;animation:none}@keyframes gsbf{50%{background:#FFD21F;color:#7F0D0D}}@media(prefers-reduced-motion:reduce){.gsb-k.fl{animation:none}}"+
  ".gsb-k i{width:9px;height:9px;border-radius:50%;background:#DC2626;display:inline-block;animation:gsbp 1.2s infinite}@keyframes gsbp{50%{opacity:.25}}"+
  ".gsb h2{color:#fff;font-size:2.9rem;line-height:1.02;margin:.25em 0 .15em;font-weight:800;letter-spacing:-.02em}.gsb h2 span{color:#FFC233}"+
  ".gsb-s{font-size:1.02rem;opacity:.95;margin:0}.gsb-s b{color:#FFC233}"+
  ".gsb-top{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.gsb-top span{background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.25);border-radius:99px;padding:4px 10px;font-size:.85rem;white-space:nowrap}"+
  ".gsb-c{flex:0 0 auto;width:400px;display:flex;flex-direction:column;gap:10px;align-items:stretch;text-align:center}"+
  ".gsb-c a.b1{background:#FFC233;color:#1E1B4B;font-weight:800;text-decoration:none;padding:14px 26px;border-radius:999px;font-size:1.08rem;box-shadow:0 8px 20px rgba(0,0,0,.3)}"+
  ".gsb-c a.b1:hover,.gsb-c a.b2:hover{filter:brightness(1.06)}"+
  ".gsb-c a.b2{display:block;background:#FF6B35;color:#fff;font-weight:800;text-decoration:none;padding:13px 20px 10px;border-radius:18px;font-size:1.14rem;line-height:1.2;box-shadow:0 8px 22px rgba(255,107,53,.45);border:2px solid #FFC233}"+
  ".gsb-c a.b2 u{text-decoration:none;background:#FFC233;color:#1E1B4B;padding:0 7px;border-radius:6px}.gsb-c a.b2 small{display:block;font-size:.8rem;font-weight:600;opacity:.95;margin-top:4px}.gsb-r{color:#fff;font-size:.86rem}.gsb-r b{color:#FFC233}.gsb-r a{color:#FFC233;font-weight:700}"+
  ".gsb-x{position:absolute;top:6px;right:8px;background:none;border:0;color:#fff;opacity:.7;font-size:1.4rem;cursor:pointer;z-index:2}"+
  "@media(max-width:820px){.gsb-k.fl{font-size:.7rem;letter-spacing:.02em;padding:6px 10px;white-space:nowrap}.gsb-in{flex-wrap:wrap;gap:14px;padding:18px 16px 16px}.gsb-ph{flex-basis:92px;height:92px;border-width:4px}"+
  ".gsb-m{flex:1 1 calc(100% - 110px)}.gsb h2{font-size:1.85rem}.gsb-s{font-size:.92rem}.gsb-c{flex:1 1 100%;width:auto}.gsb-c a.b2{font-size:1.12rem;padding:13px 16px 10px}.gsb-top span{font-size:.82rem}}";
  var st=document.createElement('style'); st.textContent=css; document.head.appendChild(st);
  var el=document.createElement('section'); el.className='gsb'; el.setAttribute('aria-label','Ganit Diwas live scoreboard');
  el.innerHTML='<div class="gsb-in"><div class="gsb-ph"><picture><source srcset="/assets/img/web/ramanujan.webp" type="image/webp"><img src="/assets/img/web/ramanujan.jpg" alt="Srinivasa Ramanujan"></picture></div>'+
    '<div class="gsb-m"><span class="gsb-k'+(live?' fl':'')+'">'+(live?'<i></i> LIVE NOW · TILL 11:59 PM TONIGHT':'GANIT DIWAS 2026 · FINAL RESULTS')+'</span>'+
    '<h2>'+(live?'Live <span>Scoreboard</span>':'Final <span>Scoreboard</span>')+'</h2>'+
    '<p class="gsb-s" id="gsb-s">Ganit Diwas 22 Challenge · celebrating Srinivasa Ramanujan\'s birthday</p><div class="gsb-top" id="gsb-top"></div></div>'+
    '<div class="gsb-c"><a class="b1" href="'+S+'/ganit/live">'+(live?'See the live scoreboard →':'See the final scoreboard →')+'</a>'+
    (live?'<a class="b2" href="'+S+'/ganit?src=banner">Register <u>FREE</u> for Ganit Diwas Today →<small>New here? Join now &amp; start solving instantly</small></a><div class="gsb-r">📩 Registered? Email in <b>Spam/Promotions</b>? · <a href="'+S+'/ganit/find">Find my challenge link →</a></div>':'<a class="b2" href="/live-events/">Next <u>FREE</u> live events →<small>26 Jan: Republic Day Puzzle Challenge</small></a><div class="gsb-r">Certificates are emailed to every child who scored 22+</div>')+'</div></div>';
  hdr.parentNode.insertBefore(el, hdr.nextSibling);
  function load(){
    fetch(S+'/ganit/stats.json').then(function(r){return r.json()}).then(function(j){
      if(j.points>0) document.getElementById('gsb-s').innerHTML='<b>'+j.points.toLocaleString('en-IN')+'</b> points · <b>'+j.solved.toLocaleString('en-IN')+'</b> sums solved'+(live?' so far — and counting!':' on Ganit Diwas 2026!');
      var md=['🥇','🥈','🥉'], top=(j.top||[]).slice(0,3);
      document.getElementById('gsb-top').innerHTML=top.map(function(x,i){return '<span>'+md[i]+' '+String(x.name).replace(/[<>&]/g,'')+' (C'+x['class']+') · '+x.points+'</span>'}).join('');
    }).catch(function(){});
  }
  load(); if(live) setInterval(load, 60000);
})();

/* "FREE LIVE Events" menu item on every page (flashes red/yellow, once a second). */
(function(){
  var ul=document.querySelector('.nav-links'); if(!ul || ul.querySelector('.lev-li')) return;
  var BP=900;   // same width at which the menu collapses into ☰
  var st=document.createElement('style'); st.textContent=
    ".nav-links .lev-li a,.nav-links .lev-li a:hover{background:#C8102E;color:#fff;font-weight:800;border-radius:99px;padding:6px 11px;white-space:nowrap;border:2px solid #FFD21F;animation:levf 1.6s steps(1,end) infinite}"+
    "@keyframes levf{50%{background:#FFD21F;color:#6B0010;border-color:#C8102E}}"+
    "@media(min-width:901px) and (max-width:1240px){.lev-li .lf{display:none}}.lev-top{display:none;background:#C8102E;color:#fff!important;text-align:center;text-decoration:none;font-weight:800;font-size:1.02rem;padding:11px 10px;border-bottom:4px solid #FFD21F}.lev-top b{display:inline-block;background:#FFD21F;color:#6B0010;border-radius:6px;padding:1px 8px;margin:0 2px;animation:levg 1.6s steps(1,end) infinite}@keyframes levg{50%{background:#fff}}"+
    "@media(max-width:"+BP+"px){.lev-top{display:block}}@media(prefers-reduced-motion:reduce){.nav-links .lev-li a,.lev-top b{animation:none}}";
  document.head.appendChild(st);
  var li=document.createElement('li'); li.className='lev-li'; li.innerHTML='<a href="/live-events/"><span class="lf">FREE </span>LIVE Events</a>';
  ul.insertBefore(li, ul.firstElementChild);
  var hdr=document.querySelector('header.header');
  if(hdr && !/^\/live-events\//.test(location.pathname)){ var a=document.createElement('a'); a.className='lev-top'; a.href='/live-events/'; a.innerHTML='<b>FREE</b> Maths &amp; Puzzles LIVE Events →'; hdr.parentNode.insertBefore(a, hdr); }
})();
