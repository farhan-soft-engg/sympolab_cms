(() => {
  const $ = (id) => document.getElementById(id);
  const resources = [
    ["sections","Sections","Page sections"],
    ["blocks","Content blocks","Flexible page content"],
    ["services","Services","Service cards and detail content"],
    ["process-steps","How we work","Process steps"],
    ["team","Team","Team member profiles"],
    ["contact-settings","Contact settings","Public contact information"],
    ["inquiries","Inquiries","Messages submitted by visitors"]
  ];
  let api = localStorage.getItem("sympolab_api") || "http://127.0.0.1:8000";
  let token = sessionStorage.getItem("sympolab_token") || "";
  let current = "services";
  let selectedId = null;
  const endpoint = (path) => api.replace(/\/$/,"") + "/api/v1/cms/" + path;
  const headers = () => ({ "Content-Type":"application/json", "Authorization":"Bearer "+token });
  function notice(message,type="success"){const el=$("notice");el.textContent=message;el.className="notice show "+type;}
  function esc(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
  async function request(path,options={}){const response=await fetch(endpoint(path),{...options,headers:{...headers(),...(options.headers||{})}});if(response.status===204)return null;const data=await response.json().catch(()=>({detail:"Unexpected server response"}));if(!response.ok)throw new Error(data.detail||"Request failed ("+response.status+")");return data;}
  function showApp(){ $("login-view").hidden=true;$("app-view").hidden=false;renderNav();load(current);}
  function renderNav(){$("resource-nav").innerHTML=resources.map(([key,label])=>'<button type="button" data-resource="'+key+'" class="'+(key===current?"active":"")+'">'+label+'</button>').join("");}
  function label(item){return item.title||item.name||item.section_key||item.email||("Record #"+item.id);}
  async function load(resource){current=resource;selectedId=null;renderNav();const info=resources.find(x=>x[0]===resource);$("page-title").textContent=info[1];$("list-title").textContent=info[1];$("list-description").textContent=info[2];$("editor-title").textContent="Content editor";$("record-json").value="";$("delete-record").disabled=true;
    try{const path=resource==="inquiries"?"admin/inquiries":"admin/"+resource;const rows=await request(path);$("records").innerHTML=rows.length?rows.map(item=>'<button type="button" class="record" data-id="'+item.id+'"><span><strong>'+esc(label(item))+'</strong><small>#'+item.id+' · '+esc(item.is_published===false?"Draft":item.status||"Content")+'</small></span><span class="arrow">→</span></button>').join(""):'<div class="empty">No records yet. Add your first record.</div>';}
    catch(error){$("records").innerHTML='<div class="empty">'+esc(error.message)+'</div>';notice(error.message,"error");}}
  function clearEditor(){selectedId=null;$("editor-title").textContent="New record";$("record-json").value='{}';$("delete-record").disabled=true;document.querySelectorAll(".record").forEach(el=>el.classList.remove("selected"));}
  $("login-form").addEventListener("submit",async e=>{e.preventDefault();$("login-error").textContent="";api=$("api-url").value.trim().replace(/\/$/,"");localStorage.setItem("sympolab_api",api);const body=new URLSearchParams({username:$("email").value,password:$("password").value});try{const res=await fetch(api+"/api/v1/auth/login",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body});const data=await res.json();if(!res.ok)throw new Error(data.detail||"Login failed");token=data.access_token;sessionStorage.setItem("sympolab_token",token);showApp();}catch(err){$("login-error").textContent=err.message==="Failed to fetch"?"Cannot reach the API. Check the API address and make sure FastAPI is running.":err.message;}});
  $("resource-nav").addEventListener("click",e=>{const b=e.target.closest("[data-resource]");if(b)load(b.dataset.resource);});
  $("records").addEventListener("click",async e=>{const b=e.target.closest("[data-id]");if(!b)return;try{const rows=await request(current==="inquiries"?"admin/inquiries":"admin/"+current);const item=rows.find(x=>String(x.id)===b.dataset.id);if(!item)return;selectedId=item.id;$("editor-title").textContent=label(item);$("record-json").value=JSON.stringify(item,null,2);$("delete-record").disabled=current==="inquiries";document.querySelectorAll(".record").forEach(el=>el.classList.toggle("selected",el===b));}catch(err){notice(err.message,"error");}});
  $("new-record").addEventListener("click",()=>{if(current==="inquiries"){notice("Inquiries are submitted by visitors; choose one to update its status.","error");return;}clearEditor();});
  $("editor-form").addEventListener("submit",async e=>{e.preventDefault();let payload;try{payload=JSON.parse($("record-json").value);}catch{notice("Please enter valid JSON.","error");return;}delete payload.id;delete payload.created_at;delete payload.updated_at;try{if(current==="inquiries"){if(!selectedId)throw new Error("Select an inquiry first.");await request("admin/inquiries/"+selectedId,{method:"PATCH",body:JSON.stringify({status:payload.status||"in_progress"})});}else{const path="admin/"+current+(selectedId?"/"+selectedId:"");await request(path,{method:selectedId?"PATCH":"POST",body:JSON.stringify(payload)});}notice("Changes saved.");await load(current);}catch(err){notice(err.message,"error");}});
  $("delete-record").addEventListener("click",async()=>{if(!selectedId||current==="inquiries")return;if(!confirm("Delete this record permanently?"))return;try{await request("admin/"+current+"/"+selectedId,{method:"DELETE"});notice("Record deleted.");await load(current);}catch(err){notice(err.message,"error");}});
  $("logout").addEventListener("click",()=>{sessionStorage.removeItem("sympolab_token");token="";$("app-view").hidden=true;$("login-view").hidden=false;});
  $("api-url").value=api;
  if(token){$("api-url").value=api;showApp();}
})();