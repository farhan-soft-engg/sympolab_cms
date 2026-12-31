(() => {
  const $ = (id) => document.getElementById(id);
  const resources = [
    ["sections","Page sections","Global homepage and menu order"],
    ["blocks","Content blocks","Home, About and page copy"],
    ["services","Services","Service cards and detail pages"],
    ["process-steps","How we work","Workflow steps and ordering"],
    ["team","Team","Team member profiles"],
    ["contact-settings","Contact settings","Public contact and social links"],
    ["projects","Projects","Portfolio projects and case studies"],
    ["general-settings","General Settings","Site identity, branding and SEO defaults"],
    ["inquiries","Inquiries","Messages submitted by visitors"],
    ["audit-log","Audit log","Administrator activity and change history"]
  ];
  const schemas = {
    sections:[["section_key","Section key (unique slug)","text"],["title","Display title","text"],["description","Description","textarea"],["sort_order","Display order (number)","number"],["is_published","Published","boolean"]],
    blocks:[["block_key","Block key","text"],["section_key","Section","text"],["label","Eyebrow / label","text"],["title","Title","text"],["subtitle","Subtitle","text"],["description","Description","textarea"],["body","Body content","textarea"],["image_url","Image URL","image"],["sort_order","Display order","number"],["is_published","Published","boolean"]],
    services:[["slug","URL slug","text"],["no","Number","text"],["title","Service title","text"],["short_description","Card description","textarea"],["description","Full description","textarea"],["image_url","Service image","image"],["features","Features (one per line)","array"],["technologies","Technologies (one per line)","array"],["sort_order","Display order","number"],["is_published","Published","boolean"]],
    "process-steps":[["no","Step number","text"],["title","Step title","text"],["subtitle","Subtitle","text"],["description","Description","textarea"],["image_url","Step image","image"],["sort_order","Display order","number"],["is_published","Published","boolean"]],
    team:[["name","Full name","text"],["designation","Designation","text"],["bio","Biography","textarea"],["image_url","Profile photo","image"],["linkedin","LinkedIn URL","url"],["sort_order","Display order","number"],["is_published","Published","boolean"]],
    "contact-settings":[["company_name","Company name","text"],["tagline","Tagline","text"],["email","Email","email"],["phone","Phone","text"],["whatsapp","WhatsApp number / link","text"],["address","Address","textarea"],["map_url","Map URL","url"],["github","GitHub URL","url"],["linkedin","LinkedIn URL","url"],["facebook","Facebook URL","url"],["is_published","Published","boolean"]],
    projects:[["slug","URL slug","text"],["title","Project title","text"],["category","Project category","text"],["short_description","Card description","textarea"],["description","Full project description","textarea"],["image_url","Project image","image"],["technologies","Technologies (one per line)","array"],["project_url","Live project URL","url"],["sort_order","Display order","number"],["is_published","Published","boolean"]],
    "general-settings":[["site_name","Website name","text"],["tagline","Brand tagline","text"],["logo_url","Logo image","image"],["favicon_url","Favicon URL","url"],["meta_title","Default SEO title","text"],["meta_description","Default SEO description","textarea"],["og_image_url","Social sharing image","image"],["canonical_url","Canonical website URL","url"],["is_published","Published","boolean"]]
  };
  let api=window.SYMPOLAB_API||localStorage.getItem("sympolab_api")||"http://127.0.0.1:8000", token=sessionStorage.getItem("sympolab_token")||"", current="overview", selectedId=null, currentRows=[], inquiryPage=1, inquiryPages=1, inquiryTotal=0, inquirySearch="", auditSearch="", inquirySearchTimer=null, auditSearchTimer=null;
  $("api-url").value=api;
  const endpoint=p=>api.replace(/\/$/,"")+"/api/v1/cms/"+p;
  const headers=()=>({"Authorization":"Bearer "+token});
  const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  function notice(msg,type="success"){$("notice").textContent=msg;$("notice").className="notice show "+type;}
  function expireSession(){token="";sessionStorage.removeItem("sympolab_token");$("app-view").hidden=true;$("login-view").hidden=false;$("login-error").textContent="Your admin session has expired. Please sign in again.";$("password").value="";}
  async function request(path,options={}){const response=await fetch(endpoint(path),{...options,headers:{...headers(),...(options.headers||{})}});if(response.status===401){expireSession();throw new Error("Your admin session has expired. Please sign in again.");}if(response.status===204)return null;const data=await response.json().catch(()=>({detail:"Unexpected server response"}));if(!response.ok)throw new Error(data.detail||"Request failed ("+response.status+")");return data;}
  function label(item){return item.title||item.name||item.section_key||item.company_name||item.email||("Record #"+item.id);}
  function formatDate(value){
    if(!value)return "";
    const date=new Date(value);
    if(Number.isNaN(date.getTime()))return "";
    return new Intl.DateTimeFormat(undefined,{dateStyle:"medium",timeStyle:"short"}).format(date);
  }
  function renderNav(){
    const items=[["overview","Overview"],...resources.map(([key,name])=>[key,name])];
    $("resource-nav").innerHTML=items.map(([key,name])=>'<button type="button" data-resource="'+key+'" class="'+(key===current?"active":"")+'">'+name+'</button>').join("");
  }
  function renderRecords(){
    const query=($("record-search")?.value||"").trim().toLowerCase();
    const rows=currentRows.filter(item=>!query||Object.values(item).some(value=>(Array.isArray(value)?value.join(" "):String(value??"")).toLowerCase().includes(query)));
    $("records").innerHTML=rows.length?rows.map(item=>{
      const meta=current==="inquiries"
        ? "#"+item.id+" · "+(item.service||"General inquiry")+" · "+(formatDate(item.created_at)||"Date unavailable")+" · "+(item.status||"new")
        : current==="audit-log"
          ? "#"+item.id+" · "+(item.actor||"Administrator")+" · "+(item.action||"change")+" · "+(item.resource||"")
          : "#"+item.id+" · "+(item.is_published===false?"Draft":item.status||"Content");
      return '<button type="button" class="record" data-id="'+item.id+'"><span><strong>'+esc(label(item))+'</strong><small>'+esc(meta)+'</small></span><span class="arrow">→</span></button>';
    }).join(""):'<div class="empty">'+(currentRows.length?"No records match your search.":"No records yet. Add your first record.")+'</div>';
  }
  async function checkApiStatus(){
    const indicator=$("api-status");
    if(!indicator)return;
    indicator.textContent="Checking API…";indicator.className="api-status checking";
    try{
      const response=await fetch(api.replace(/\/$/,"")+"/api/health",{cache:"no-store",signal:AbortSignal.timeout(6000)});
      if(!response.ok)throw new Error("API health check failed");
      const result=await response.json();
      if(result.status!=="ok")throw new Error("API is not ready");
      indicator.textContent="API online";indicator.className="api-status online";
    }catch(_){
      indicator.textContent="API offline";indicator.className="api-status offline";
    }
  }
  function fieldHtml(field,value){const [key,label,type]=field, id="field-"+key, val=type==="array"?(Array.isArray(value)?value.join("\n"):(value||"")):(value??"");
    if(type==="boolean")return '<label class="field-check"><input id="'+id+'" type="checkbox" '+(value!==false?"checked":"")+'> '+esc(label)+'</label>';
    if(type==="number"){const hint=current==="sections"&&key==="sort_order"?'The section is inserted at this number. Existing sections automatically shift to make room.':'';return '<label class="field"><span>'+esc(label)+'</span><input id="'+id+'" type="number" min="1" step="1" value="'+esc(val===""?"":val)+'" '+(current==="sections"&&key==="sort_order"?'required':'')+'>'+(hint?'<small class="field-hint">'+hint+'</small>':'')+'</label>';}
    if(type==="textarea"||type==="array")return '<label class="field"><span>'+esc(label)+'</span><textarea id="'+id+'" rows="'+(type==="array"?4:3)+'" '+(type==="array"?'placeholder="Enter one item per line"':'')+'>'+esc(val)+'</textarea></label>';
    const inputType=type==="image"?"url":type;
    return '<label class="field"><span>'+esc(label)+'</span><div class="field-inline"><input id="'+id+'" type="'+inputType+'" value="'+esc(val)+'" '+(type==="image"?'placeholder="https://… or upload an image"':'')+'>'+ (type==="image"?'<input class="file-input" id="upload-'+key+'" type="file" accept="image/png,image/jpeg,image/webp,image/gif" aria-label="Upload '+esc(label)+'">':'')+'</div>'+(type==="image"?'<small class="field-hint">Paste an image URL or choose a file to upload.</small><img class="image-preview" id="preview-'+key+'" src="'+esc(val)+'" alt="" '+(val?'':'hidden')+'><button class="image-clear" type="button" data-image-clear="'+key+'" '+(val?'':'hidden')+'>Remove image</button>':'')+'</label>';
  }
  function renderEditor(item={}){const isInquiry=current==="inquiries",isAuditLog=current==="audit-log",isProtectedSection=current==="sections"&&selectedId&&["home","services","projects","about","contact"].includes(String(item.section_key||"").toLowerCase()),schema=schemas[current]||[];
    if(current==="sections"&&!selectedId&&item.sort_order==null)item={...item,sort_order:currentRows.length+1};
    $("editor-title").textContent=selectedId?"Edit "+label(item):(isInquiry?"Inquiry details":"New "+(resources.find(x=>x[0]===current)?.[1]||"record"));
    $("editor-description").textContent=isInquiry?"Review the visitor's message and update its status.":isProtectedSection?"This is a core website section. You can edit its content and order, but it cannot be deleted.":"Update the fields below, then save your changes.";
    if(isAuditLog){
      $("editor-fields").innerHTML='<div class="detail-read audit-detail"><b>'+esc((item.action||"").toUpperCase())+' · '+esc(item.resource||"")+'</b><span>Event #'+esc(item.id)+'</span><span>Administrator: '+esc(item.actor||"Unknown")+'</span><span>Record ID: '+esc(item.record_id??"—")+'</span><span>Timestamp: '+esc(formatDate(item.created_at)||"Date unavailable")+'</span><p>This audit entry stores change metadata only. It does not contain the edited content or visitor message.</p></div>';
    }
    else if(isInquiry){
      const email=String(item.email||"");
      const phone=String(item.phone||"");
      const phoneLink=phone.replace(/[^+0-9]/g,"");
      $("editor-fields").innerHTML=
        '<div class="detail-read"><b>'+esc(item.name)+'</b>'+
        '<span>Inquiry #'+esc(item.id)+'</span>'+
        '<span>Received: '+esc(formatDate(item.created_at)||"Date unavailable")+'</span>'+
        '<span>Email: <a href="mailto:'+email.split("@").map(encodeURIComponent).join("@")+'">'+esc(email)+'</a></span>'+
        (phone?'<span>Phone: <a href="tel:'+esc(phoneLink)+'">'+esc(phone)+'</a></span>':'<span>No phone provided</span>')+
        '<span>Service: '+esc(item.service||"Not specified")+'</span>'+
        '<p>'+esc(item.project_details)+'</p>'+
        '<label class="field"><span>Inquiry status</span><select id="field-status"><option value="new">New</option><option value="in_progress">In progress</option><option value="completed">Completed</option><option value="spam">Spam</option></select></label></div>';
      $("field-status").value=item.status||"new";
    }
    else {$("editor-fields").innerHTML=schema.map(f=>fieldHtml(f,item[f[0]])).join("")||'<p class="muted">Add fields to this content record using the structured editor.</p>';
      schema.filter(f=>f[2]==="image").forEach(f=>{const input=$("field-"+f[0]),preview=$("preview-"+f[0]),file=$("upload-"+f[0]),clear=$("editor-fields").querySelector('[data-image-clear="'+f[0]+'"]');input.addEventListener("input",()=>{preview.src=input.value;preview.hidden=!input.value;if(clear)clear.hidden=!input.value;});if(clear)clear.addEventListener("click",()=>{input.value="";preview.removeAttribute("src");preview.hidden=true;clear.hidden=true;input.dispatchEvent(new Event("change",{bubbles:true}));});file.addEventListener("change",async()=>{const chosen=file.files[0];if(!chosen)return;const form=new FormData();form.append("file",chosen);try{notice("Uploading image…");const result=await request("admin/uploads",{method:"POST",body:form});input.value=result.url;preview.src=result.url;preview.hidden=false;if(clear)clear.hidden=false;notice("Image uploaded. Save the record to apply it.");}catch(err){notice(err.message,"error");}finally{file.value="";}});});
    }
    $("delete-record").disabled=!selectedId||isInquiry||isAuditLog||isProtectedSection;$("delete-record").hidden=isInquiry||isAuditLog||isProtectedSection;$("save-record").textContent=isInquiry?"Update status":"Save changes";$("save-record").hidden=isAuditLog;
  }
  function clearEditor(){selectedId=null;document.querySelectorAll(".record").forEach(x=>x.classList.remove("selected"));renderEditor({});}
  async function loadOverview(){
    current="overview";selectedId=null;renderNav();
    $("page-title").textContent="Dashboard overview";
    $("list-title").textContent="Website at a glance";
    $("list-description").textContent="Live content publishing and visitor inquiry statistics.";
    $("export-inquiries").hidden=true;$("new-record").hidden=true;$("inquiry-filter-wrap").hidden=true;$("inquiry-pagination").hidden=true;
    $("record-search").value="";$("record-search").parentElement.hidden=true;inquirySearch="";auditSearch="";if(inquirySearchTimer)clearTimeout(inquirySearchTimer);if(auditSearchTimer)clearTimeout(auditSearchTimer);
    $("editor-panel").hidden=true;$("content-layout").classList.add("dashboard-mode");
    $("records").innerHTML='<div class="empty">Loading dashboard statistics…</div>';
    try{
      const data=await request("admin/dashboard/summary");
      const statuses=[["New",data.inquiries.new,"new"],["In progress",data.inquiries.in_progress,"in_progress"],["Completed",data.inquiries.completed,"completed"],["Spam",data.inquiries.spam,"spam"]];
      const labels={sections:"Sections",blocks:"Content blocks",services:"Services",process_steps:"How we work",team:"Team",contact_settings:"Contact settings",projects:"Projects",general_settings:"General Settings"};
      $("records").innerHTML=
        '<section class="overview-section"><h3>Visitor inquiries</h3><div class="overview-grid inquiry-stats">'+
        '<button class="overview-card total-card" data-overview-resource="inquiries"><span>Total inquiries</span><strong>'+Number(data.inquiries.total||0)+'</strong><small>View all messages →</small></button>'+
        statuses.map(([name,count,status])=>'<button class="overview-card" data-overview-filter="'+status+'"><span>'+name+'</span><strong>'+Number(count||0)+'</strong><small>Filter inquiries →</small></button>').join("")+
        '</div></section><section class="overview-section"><h3>Website content</h3><div class="overview-grid content-stats">'+
        Object.entries(data.content||{}).map(([key,count])=>'<button class="overview-card content-card" data-overview-resource="'+key+'"><span>'+labels[key]+'</span><strong>'+Number(count.total||0)+'</strong><small>'+Number(count.published||0)+' published · '+Number(count.draft||0)+' drafts</small><em>Manage content →</em></button>').join("")+
        '</div></section>';
    }catch(error){$("records").innerHTML='<div class="empty">'+esc(error.message)+'</div>';notice(error.message,"error");}
  }
  async function load(resource){if(resource==="overview"){await loadOverview();return;}const previous=current;if(previous!==resource){inquiryPage=1;if(inquirySearchTimer)clearTimeout(inquirySearchTimer);if(auditSearchTimer)clearTimeout(auditSearchTimer);}current=resource;selectedId=null;renderNav();$("editor-panel").hidden=false;$("record-search").parentElement.hidden=false;$("record-search").placeholder=resource==="inquiries"?"Search all inquiries…":"Search this section…";if(resource!=="inquiries"&&resource!=="audit-log"){$("record-search").value="";inquirySearch="";auditSearch="";if(inquirySearchTimer)clearTimeout(inquirySearchTimer);if(auditSearchTimer)clearTimeout(auditSearchTimer);}$("content-layout").classList.remove("dashboard-mode");const info=resources.find(x=>x[0]===resource);$("export-inquiries").hidden=resource!=="inquiries";$("new-record").hidden=resource==="inquiries"||resource==="audit-log";$("inquiry-filter-wrap").hidden=resource!=="inquiries";$("audit-filter-wrap").hidden=resource!=="audit-log";if(resource==="audit-log"){$("record-search").value=auditSearch;}$("audit-action-filter").value=resource==="audit-log"?$("audit-action-filter").value:"";$("audit-resource-filter").value=resource==="audit-log"?$("audit-resource-filter").value:"";$("page-title").textContent=info[1];$("list-title").textContent=info[1];$("list-description").textContent=info[2];$("records").innerHTML='<div class="empty">Loading records…</div>';clearEditor();
    try{const filter=resource==="inquiries"?$("inquiry-filter").value:"";if(resource==="inquiries"||resource==="audit-log"){const params=new URLSearchParams({page:String(inquiryPage),per_page:"25"});if(resource==="inquiries"){if(filter)params.set("status_filter",filter);if(inquirySearch)params.set("search",inquirySearch);}else{const action=$("audit-action-filter").value;const auditResource=$("audit-resource-filter").value;if(action)params.set("action",action);if(auditResource)params.set("resource",auditResource);if(auditSearch)params.set("search",auditSearch);}const result=await request("admin/"+(resource==="audit-log"?"audit-log":"inquiries")+"?"+params.toString());currentRows=result.items;inquiryPage=result.page;inquiryPages=Math.max(1,result.pages);inquiryTotal=result.total;$("inquiry-pagination").hidden=false;$("inquiry-page-label").textContent="Page "+inquiryPage+" of "+inquiryPages+" · "+inquiryTotal+(resource==="audit-log"?" events":" inquiries");$("inquiry-prev").disabled=inquiryPage<=1;$("inquiry-next").disabled=inquiryPage>=inquiryPages;}else{currentRows=await request("admin/"+resource);$("inquiry-pagination").hidden=true;}renderRecords();}
    catch(error){$("records").innerHTML='<div class="empty">'+esc(error.message)+'</div>';notice(error.message,"error");}
  }
  $("login-form").addEventListener("submit",async e=>{e.preventDefault();$("login-error").textContent="";api=$("api-url").value.trim().replace(/\/$/,"");localStorage.setItem("sympolab_api",api);const body=new URLSearchParams({username:$("email").value,password:$("password").value});try{const res=await fetch(api+"/api/v1/auth/login",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body});const data=await res.json();if(!res.ok)throw new Error(data.detail||"Login failed");token=data.access_token;sessionStorage.setItem("sympolab_token",token);$("login-view").hidden=true;$("app-view").hidden=false;checkApiStatus();renderNav();load(current);}catch(err){$("login-error").textContent=err.message==="Failed to fetch"?"Cannot reach the API. Check the API address and make sure FastAPI is running.":err.message;}});
  $("resource-nav").addEventListener("click",e=>{const b=e.target.closest("[data-resource]");if(b)load(b.dataset.resource);});
  $("records").addEventListener("click",e=>{
    const target=e.target.closest("[data-overview-resource]");
    if(target){
      // Dashboard summary uses API field names (underscores), while the
      // sidebar uses the CMS route slugs (hyphens). Normalize both here.
      const resourceAliases={
        process_steps:"process-steps",
        contact_settings:"contact-settings",
        general_settings:"general-settings"
      };
      const resource=resourceAliases[target.dataset.overviewResource]||target.dataset.overviewResource;
      if(resources.some(item=>item[0]===resource))load(resource);
      else notice("This dashboard section is not available yet.","error");
      return;
    }
    const filter=e.target.closest("[data-overview-filter]");
    if(filter){$("inquiry-filter").value=filter.dataset.overviewFilter;load("inquiries");}
  });
  $("record-search").addEventListener("input",()=>{
    if(current==="audit-log"){if(auditSearchTimer)clearTimeout(auditSearchTimer);auditSearchTimer=setTimeout(()=>{if(current!=="audit-log")return;auditSearch=$("record-search").value.trim();inquiryPage=1;load("audit-log");},300);return;}if(current!=="inquiries"){renderRecords();return;}
    if(inquirySearchTimer)clearTimeout(inquirySearchTimer);
    inquirySearchTimer=setTimeout(()=>{
      inquirySearch=$("record-search").value.trim();
      inquiryPage=1;
      load("inquiries");
    },300);
  });
  $("inquiry-filter").addEventListener("change",()=>{if(current==="inquiries"){inquiryPage=1;load(current);}});
  $("audit-action-filter").addEventListener("change",()=>{if(current==="audit-log"){inquiryPage=1;load(current);}});
  $("audit-resource-filter").addEventListener("change",()=>{if(current==="audit-log"){inquiryPage=1;load(current);}});
  $("inquiry-prev").addEventListener("click",()=>{if((current==="inquiries"||current==="audit-log")&&inquiryPage>1){inquiryPage--;load(current);}});
  $("inquiry-next").addEventListener("click",()=>{if((current==="inquiries"||current==="audit-log")&&inquiryPage<inquiryPages){inquiryPage++;load(current);}});
  $("export-inquiries").addEventListener("click",async()=>{
    const button=$("export-inquiries");
    button.disabled=true;
    try{
      const params=new URLSearchParams();
      const filter=$("inquiry-filter").value;
      const search=$("record-search").value.trim();
      if(filter)params.set("status_filter",filter);
      if(search)params.set("search",search);
      const suffix=params.toString()?"?"+params.toString():"";
      const response=await fetch(endpoint("admin/inquiries/export.csv")+suffix,{headers:headers()});
      if(response.status===401){expireSession();throw new Error("Your admin session has expired. Please sign in again.");}
      if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(data.detail||"Could not export inquiries.");}
      const blob=await response.blob();
      const url=URL.createObjectURL(blob);
      const link=document.createElement("a");
      link.href=url;link.download="sympolab-inquiries.csv";
      document.body.appendChild(link);link.click();link.remove();
      URL.revokeObjectURL(url);
      notice("Inquiry export downloaded.");
    }catch(error){notice(error.message,"error");}
    finally{button.disabled=false;}
  });

  $("records").addEventListener("click",e=>{const b=e.target.closest("[data-id]");if(!b)return;const item=currentRows.find(x=>String(x.id)===b.dataset.id);if(!item)return;selectedId=item.id;renderEditor(item);document.querySelectorAll(".record").forEach(x=>x.classList.toggle("selected",x===b));});
  $("new-record").addEventListener("click",()=>{if(current==="inquiries"){notice("Select an inquiry to update its status.","error");return;}clearEditor();});
  $("editor-form").addEventListener("submit",async e=>{e.preventDefault();try{if(current==="audit-log")throw new Error("Audit log entries are read-only.");if(current==="inquiries"){if(!selectedId)throw new Error("Select an inquiry first.");await request("admin/inquiries/"+selectedId,{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({status:$("field-status").value})});}
    else{const payload={};for(const [key,,type] of schemas[current]||[]){const el=$("field-"+key);if(!el)continue;payload[key]=type==="boolean"?el.checked:type==="number"?(el.value===""?0:Number(el.value)):type==="array"?el.value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean):el.value.trim();}const path="admin/"+current+(selectedId?"/"+selectedId:"");await request(path,{method:selectedId?"PATCH":"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});}
    notice("Changes saved successfully.");await load(current);
  }catch(err){notice(err.message,"error");}});
  $("delete-record").addEventListener("click",async()=>{if(!selectedId||current==="inquiries")return;if(!confirm("Delete this record permanently?"))return;try{await request("admin/"+current+"/"+selectedId,{method:"DELETE"});notice("Record deleted.");await load(current);}catch(err){notice(err.message,"error");}});
  $("logout").addEventListener("click",()=>{sessionStorage.removeItem("sympolab_token");token="";$("app-view").hidden=true;$("login-view").hidden=false;});
  $("api-url").value=api;
  if(token){$("login-view").hidden=true;$("app-view").hidden=false;checkApiStatus();renderNav();load(current);}
})();