(() => {
 const root=document.getElementById("service");
 const api=(window.SYMPOLAB_API||"http://127.0.0.1:8000").replace(/\/$/,"");
 const slug=new URLSearchParams(location.search).get("slug");
 const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 if(!slug){root.innerHTML="<h1>Service not found</h1><p>Choose a service from our website.</p>";return;}
 fetch(api+"/api/v1/public/services/"+encodeURIComponent(slug)).then(async response=>{if(!response.ok)throw new Error("This service is not available right now.");return response.json();}).then(item=>{
  document.title=item.title+" | SympoLab";
  const features=(item.features||[]).map(x=>"<li>"+esc(x)+"</li>").join("");
  const tech=(item.technologies||[]).map(x=>"<li>"+esc(x)+"</li>").join("");
  root.innerHTML='<p class="eyebrow">SYMPOLAB SERVICES / '+esc(item.no||"")+'</p><h1>'+esc(item.title)+'</h1><p>'+esc(item.short_description||"")+'</p>'+(item.image_url?'<img class="service-image" src="'+esc(item.image_url)+'" alt="'+esc(item.title)+'">':"")+'<p>'+esc(item.description||"")+'</p><div class="detail-grid"><section class="detail-card"><h2>What’s included</h2><ul>'+features+'</ul></section><section class="detail-card"><h2>Technologies</h2><ul>'+tech+'</ul></section></div><a class="cta" href="./quote.html?service='+encodeURIComponent(item.slug||slug)+'">Get a quote ↗</a>';
 }).catch(error=>{root.innerHTML="<h1>Unable to load this service</h1><p>"+esc(error.message)+"</p><a class='back' href='./index.html#services'>Return to services</a>";});
})();