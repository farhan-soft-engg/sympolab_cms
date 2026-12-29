(() => {
 const api=(window.SYMPOLAB_API||"https://sympolab-cms-api.onrender.com").replace(/\/$/,"");
 const form=document.getElementById("quote-form"),status=document.getElementById("quote-status"),button=document.getElementById("quote-submit"),choice=document.getElementById("service-choice");
 const slug=new URLSearchParams(location.search).get("service");
 const names={"web-application-development":"Web Application Development","software-erp-solutions":"Software & ERP Solutions","api-backend-engineering":"API & Backend Engineering","mobile-app-development":"Mobile App Development","ui-ux-design":"UI/UX Design","it-consultancy":"IT Consultancy"};
 if(slug&&names[slug])choice.value=names[slug];
 const show=(msg,type="")=>{status.textContent=msg;status.className="quote-status "+type;};
 form.querySelectorAll("input,select,textarea").forEach(el=>el.addEventListener("input",()=>el.setCustomValidity("")));
 form.addEventListener("submit",async e=>{
  e.preventDefault();
  const name=form.elements.name,email=form.elements.email,phone=form.elements.phone,service=form.elements.service,details=form.elements.project_details;
  name.value=name.value.trim();email.value=email.value.trim();phone.value=phone.value.trim();details.value=details.value.trim();
  name.setCustomValidity(name.value.length<2?"Please enter your full name (at least 2 characters).":"");
  phone.setCustomValidity(phone.value.replace(/\D/g,"").length<7?"Please enter a valid phone number with at least 7 digits.":"");
  details.setCustomValidity(details.value.length<20?"Please describe your project in at least 20 characters.":"");
  if(!form.reportValidity())return;
  const f=new FormData(form),payload={name:name.value,email:email.value,phone:phone.value,service:String(f.get("service")).trim(),project_details:details.value,website:String(f.get("website")||"").trim()};
  button.disabled=true;button.textContent="Submitting…";show("");
  try{const r=await fetch(api+"/api/v1/cms/inquiries",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)}),data=await r.json().catch(()=>({}));if(!r.ok)throw new Error(data.detail||"Unable to submit your inquiry. Please try again.");form.reset();show("Thank you! Your inquiry has been received. Our team will contact you soon.","success");}
  catch(err){show(err.message||"Network error. Please try again.","error");}
  finally{button.disabled=false;button.textContent="Submit inquiry ↗";}
 });
})();