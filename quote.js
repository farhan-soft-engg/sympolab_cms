(() => {
 const api=(window.SYMPOLAB_API||"https://sympolab-cms-api.onrender.com").replace(/\/$/,"");
 const form=document.getElementById("quote-form"),status=document.getElementById("quote-status"),button=document.getElementById("quote-submit"),choice=document.getElementById("service-choice");
 const phone=form.elements.phone;
 phone.addEventListener("input",()=>phone.setCustomValidity("")); 
 phone.addEventListener("blur",()=>{const digits=phone.value.replace(/\\D/g,"");phone.setCustomValidity(digits.length<7||digits.length>15?"Enter a valid phone number with 7 to 15 digits.":"");});
 const slug=new URLSearchParams(location.search).get("service");
 const names={"web-application-development":"Web Application Development","software-erp-solutions":"Software & ERP Solutions","api-backend-engineering":"API & Backend Engineering","mobile-app-development":"Mobile App Development","ui-ux-design":"UI/UX Design","it-consultancy":"IT Consultancy"};
 if(slug&&names[slug])choice.value=names[slug];
 const show=(msg,type="")=>{status.textContent=msg;status.className="quote-status "+type;};
 form.addEventListener("submit",async e=>{
  e.preventDefault();const f=new FormData(form),name=String(f.get("name")||"").trim(),email=String(f.get("email")||"").trim(),phoneValue=String(f.get("phone")||"").trim(),digits=phoneValue.replace(/\\D/g,""),service=String(f.get("service")||"").trim(),details=String(f.get("project_details")||"").trim();
  phone.setCustomValidity(digits.length<7||digits.length>15?"Enter a valid phone number with 7 to 15 digits.":"");
  if(!form.reportValidity())return;
  if(name.length<2||!service||details.length<5){show("Please complete every required field correctly.","error");return;}
  const payload={name,email,phone:phoneValue,service,project_details:details,website:String(f.get("website")||"").trim()};
  button.disabled=true;button.textContent="Submitting…";show("");
  try{const r=await fetch(api+"/api/v1/cms/inquiries",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)}),data=await r.json().catch(()=>({}));if(!r.ok)throw new Error(data.detail||"Unable to submit your inquiry. Please try again.");form.reset();show("Thank you! Your inquiry has been received. Our team will contact you soon.","success");}
  catch(err){show(err.message||"Network error. Please try again.","error");}
  finally{button.disabled=false;button.textContent="Submit inquiry ↗";}
 });
})();