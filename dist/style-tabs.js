/* Preserve existing hash links, including individual analysis and method cards. */
(()=>{
  "use strict";
  const root=document.getElementById("styleMaps");
  const nav=root.querySelector(".style-tabs");
  const links=[...nav.querySelectorAll("a")];
  const panels=links.map(a=>document.getElementById(a.hash.slice(1)));
  const picker=document.getElementById("styleAssetFilter");
  const guide=document.getElementById("style-guide");
  const home=()=>window.scrollTo({top:0,behavior:"instant"});
  links.forEach((a,i)=>a.setAttribute("aria-controls",panels[i].id));

  function show(){
    const target=document.getElementById(location.hash.slice(1));
    const active=panels.find(p=>p.contains(target))||panels[0];
    links.forEach((a,i)=>{
      const chosen=panels[i]===active;
      panels[i].hidden=!chosen;
      if(chosen)a.setAttribute("aria-current","page");
      else a.removeAttribute("aria-current");
    });
    picker.hidden=active.id!=="carry-convexity";
    if(active===guide)guide.querySelector(".sm-guide").open=true;
    const nested=target&&target!==active&&active.contains(target);
    if(nested){
      if(target.matches("details.sa-stage"))target.open=true;
      for(let p=target.parentElement;p&&p!==root;p=p.parentElement){
        if(p.tagName==="DETAILS")p.open=true;
      }
      target.scrollIntoView({block:"start",behavior:"instant"});
    }else home();
  }

  // Run after the existing market and wing selection handlers.
  document.addEventListener("click",e=>{
    const a=e.target.closest("a[href^='#']");
    if(!a||!a.hash||e.defaultPrevented||e.button!==0||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey)return;
    if(!panels.some(p=>p.contains(document.getElementById(a.hash.slice(1)))))return;
    e.preventDefault();
    if(location.hash!==a.hash)history.pushState(null,"",a.hash);
    show();
  });
  nav.addEventListener("keydown",e=>{
    const i=links.indexOf(e.target);
    if(i<0)return;
    const next={ArrowLeft:(i+links.length-1)%links.length,ArrowRight:(i+1)%links.length,
                Home:0,End:links.length-1}[e.key];
    if(next==null)return;
    e.preventDefault();links[next].focus();links[next].click();
  });
  window.addEventListener("hashchange",show);
  if("scrollRestoration" in history)history.scrollRestoration="manual";
  show();
  // Browsers sometimes apply the initial fragment after deferred scripts.
  window.addEventListener("load",()=>requestAnimationFrame(show),{once:true});
})();
