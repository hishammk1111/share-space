"use strict";

const main = document.querySelector("#main");
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[c]));
const money = value => new Intl.NumberFormat("en-IN", {style:"currency", currency:"INR", maximumFractionDigits: value % 100 ? 2 : 0}).format(value / 100);
const labelMode = mode => mode === "rehearsal" ? "Local rehearsal" : mode === "razorpay_test" ? "Razorpay Test Mode" : "Checkout needs configuration";
const statuses = {confirmed:"Confirmed", pending:"Awaiting payment", expired:"Hold expired", review:"Payment needs review", returned:"Returned"};
const pin = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0Z"/><circle cx="12" cy="10" r="2.4"/></svg>';
const searchIcon = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></svg>';
const filters = {kind:"all", category:"", text:"", area:"", max:"", start:"", end:"", available:false, open:false};
let session, allItems = [], routeVersion = 0, noticeTimer, checkoutLibrary;
const by = selector => main.querySelector(selector);
const option = (name, selected) => `<option value="${esc(name)}" ${name === selected ? "selected" : ""}>${esc(name)}</option>`;

async function api(path, data) {
  const config = data === undefined ? {} : {method:"POST", headers:{"Content-Type":"application/json","X-ShareSpace":"1"}, body:JSON.stringify(data)};
  const response = await fetch(path, config);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "The request could not be completed.");
  return result;
}
function notice(text) {
  const box = document.querySelector("#notice");
  clearTimeout(noticeTimer);
  box.textContent = text;
  noticeTimer = setTimeout(() => box.textContent = "", 6000);
}
function updateNav(section) {
  document.querySelector("#admin-nav").hidden = !session.user?.admin;
  document.querySelector("#account").innerHTML = session.user
    ? `<a class="signin userbtn" href="#account">${esc(session.user.name)}</a>`
    : '<a class="signin" href="#login">Sign in</a>';
  document.querySelectorAll("[data-nav]").forEach(a => a.classList.toggle("active", a.dataset.nav === section));
}
function go(hash) {
  if (location.hash.slice(1) === hash) route();
  else location.hash = hash;
}
function loginLink(next) { return "#login?next=" + encodeURIComponent(next); }
function safeNext(value) {
  return /^(browse|activity|new|admin|account|item\/\d+)$/.test(value || "") ? value : "browse";
}
function typeTag(item) {
  return `<span class="type ${item.kind}">${item.kind === "rent" ? "For rent" : "For sale"}</span>`;
}
function card(item) {
  return `<a class="card" href="#item/${item.id}"><div class="card-img"><img loading="lazy" src="${esc(item.photo)}" alt="${esc(item.title)}">${typeTag(item)}</div>
    <div class="card-body"><div class="line"><h3 class="card-title">${esc(item.title)}</h3><span class="price">${money(item.price)}${item.kind==="rent" ? "<small> / day</small>" : ""}</span></div>
    <div class="card-loc">${pin} ${esc(item.area)}${!item.available ? (item.kind==="sale" ? " · Reserved" : " · Booked for these dates") : ""}</div>
    ${item.matched ? `<p class="reason">Shared terms · ${item.matched.map(esc).join(", ")}</p>` : ""}</div></a>`;
}
function renderCards() {
  const words = filters.text.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const items = allItems.filter(i => {
    const haystack = [i.title, i.area, i.category, i.tags, i.description].join(" ").toLowerCase();
    return (filters.kind === "all" || i.kind === filters.kind) && (!filters.category || i.category === filters.category)
      && (!filters.area || i.area.toLowerCase().includes(filters.area.toLowerCase()))
      && (filters.max === "" || i.price <= Number(filters.max)*100) && (!filters.available || i.available)
      && words.every(word => haystack.includes(word));
  });
  by("#result-count").textContent = `${items.length} ${items.length===1 ? "listing" : "listings"}`;
  by("#cards").innerHTML = items.map(card).join("");
  by("#no-match").hidden = items.length !== 0;
  main.querySelectorAll("[data-kind]").forEach(b => {
    b.classList.toggle("on", b.dataset.kind === filters.kind);
    b.setAttribute("aria-pressed", String(b.dataset.kind === filters.kind));
  });
}
async function loadBrowse(version) {
  const dates = new URLSearchParams();
  if (filters.start && filters.end) {dates.set("start", filters.start); dates.set("end", filters.end);}
  const items = await api("/api/listings?" + dates);
  if (version !== routeVersion) return;
  allItems = items;
  const feature = items.find(i => i.id === 1) || items.find(i => i.available) || items[0];
  main.innerHTML = `${feature ? `<section class="hero"><div class="hero-copy"><h1>Great finds.<br><em>Close to home.</em></h1><p>Buy, sell and rent from people around you.</p></div>
    <a class="feature" href="#item/${feature.id}"><img src="${esc(feature.photo)}" alt="${esc(feature.title)}"><div class="feature-meta"><div><small>Featured listing</small><b>${esc(feature.title)} · ${money(feature.price)}${feature.kind==="rent" ? "/day" : ""}</b></div><span class="arrow" aria-hidden="true">↗</span></div></a></section>` : ""}
    <section aria-labelledby="explore-title"><div class="explorehead"><h2 id="explore-title">Explore listings</h2><label class="searchbox">${searchIcon}<input type="search" id="search" aria-label="Search listings" placeholder="Search items, activities or areas" value="${esc(filters.text)}"></label></div>
    <div class="filterbar"><div class="tabs" role="group" aria-label="Offer type"><button data-kind="all">All items</button><button data-kind="rent">Rent</button><button data-kind="sale">Buy</button></div>
    <select id="category" aria-label="Filter by category"><option value="">All categories</option>${session.categories.map(c=>option(c,filters.category)).join("")}</select>
    <button class="secondary" id="more-filters" aria-expanded="${filters.open}">Filters ▾</button></div>
    <form id="filter-form" class="filters" ${filters.open ? "" : "hidden"}><label>Pickup area<input name="area" value="${esc(filters.area)}"></label>
    <label>Maximum price (₹)<input type="number" min="0" step=".01" name="max" value="${esc(filters.max)}"></label>
    <label>Available from<input type="date" name="start" min="${session.today}" value="${esc(filters.start)}"></label>
    <label>Available through<input type="date" name="end" min="${session.today}" value="${esc(filters.end)}"></label>
    <label class="check"><input type="checkbox" name="available" ${filters.available ? "checked" : ""}> Available only</label>
    <button class="btn">Apply filters</button><button type="button" class="secondary" id="clear">Reset filters</button><div class="error" role="alert"></div></form>
    <p id="result-count" class="count" aria-live="polite"></p><div id="cards" class="grid"></div><div id="no-match" class="empty no-match" hidden><h3>No matching listings</h3><button class="link" id="reset-results">Clear filters</button></div></section>`;
  by("#search").oninput = e => {filters.text=e.target.value; renderCards();};
  by("#category").onchange = e => {filters.category=e.target.value; renderCards();};
  main.querySelectorAll("[data-kind]").forEach(b => b.onclick=()=>{filters.kind=b.dataset.kind;renderCards();});
  by("#more-filters").onclick = e => {filters.open=!filters.open;by("#filter-form").hidden=!filters.open;e.currentTarget.setAttribute("aria-expanded",filters.open);};
  by("#filter-form").onsubmit = e => {
    e.preventDefault();
    const form = e.target.elements;
    const start = form.start.value, end=form.end.value;
    if (Boolean(start)!==Boolean(end) || end<start) {by(".error").textContent="Choose both dates in chronological order.";return;}
    Object.assign(filters,{start,end,area:form.area.value,max:form.max.value,available:form.available.checked || Boolean(start)});
    route(false);
  };
  by("#clear").onclick = by("#reset-results").onclick = () => {
    Object.assign(filters,{kind:"all",category:"",text:"",area:"",max:"",start:"",end:"",available:false});
    route(false);
  };
  renderCards();
}
function bindForm(selector, action) {
  const form = by(selector);
  form.onsubmit = async event => {
    event.preventDefault();
    const button = form.querySelector("[type=submit],button.btn");
    button.disabled = true;
    form.querySelector(".error").textContent = "";
    try {await action(form);} catch (err) {form.querySelector(".error").textContent = err.message;}
    finally {button.disabled=false;}
  };
}
function authPage(register, next) {
  const destination=safeNext(next);
  main.innerHTML = `<section class="form-page"><a class="back" href="#browse">← Explore listings</a><h1 class="page-title">${register ? "Create an account" : "Welcome back"}</h1>
    <form id="auth" class="panel form-stack">${register ? '<label>Name<input name="name" autocomplete="name" minlength="2" maxlength="70" required></label>' : ""}
    <label>Email<input type="email" name="email" autocomplete="email" required></label><label>Password<input type="password" name="password" autocomplete="${register ? "new-password" : "current-password"}" minlength="${register?8:1}" maxlength="128" required></label>
    <p class="error" role="alert"></p><button class="btn wide" type="submit">${register?"Create account":"Sign in"}</button>
    <p class="login-footer"><a class="link" href="#${register?"login":"register"}?next=${encodeURIComponent(destination)}">${register?"Already registered? Sign in":"New to ShareSpace? Create an account"}</a></p></form></section>`;
  bindForm("#auth",async form=>{
    session.user=await api(register?"/api/register":"/api/login", Object.fromEntries(new FormData(form)));
    go(destination);
  });
}
function accountPage() {
  main.innerHTML = `<section class="form-page"><h1 class="page-title">Your account</h1><div class="panel form-stack"><h2>${esc(session.user.name)}</h2><p>${esc(session.user.email)}</p>
    <div id="review"></div><a class="secondary" href="#activity">My activity</a> <button class="secondary" id="logout">Sign out</button></div></section>`;
  const panel=by("#review");
  if(session.user.verified){
    panel.textContent="Email verified";
  }else if(!session.email_delivery){
    panel.textContent="Email unverified. Email delivery is unavailable on this installation.";
  }else{
    panel.innerHTML=`<p>Verify your email to display an email badge on your listings.</p><button class="secondary" id="send-code">Send email code</button>
      <form id="email-form" class="form-stack"><label>Email code<input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" required></label>
      <p class="error" role="alert"></p><button class="btn">Verify email</button></form>`;
    by("#send-code").onclick=async e=>{
      const button=e.currentTarget;button.disabled=true;
      try{await api("/api/verification",{action:"send"});notice("Check your inbox. The code lasts 10 minutes.");}
      catch(err){notice(err.message);}finally{button.disabled=false;}
    };
    bindForm("#email-form",async form=>{
      await api("/api/verification",{action:"confirm",code:form.elements.code.value});
      await route(false);
    });
  }
  by("#logout").onclick=async()=>{try{await api("/api/logout",{});session.user=null;go("browse");}catch(e){notice(e.message);}};
}
function newPage() {
  main.innerHTML=`<section class="form-page"><a class="back" href="#browse">← Explore listings</a><h1 class="page-title">List an item</h1>
    <form class="panel form-stack" id="new"><label>Item name<input name="title" minlength="3" maxlength="80" required></label>
    <div class="fields"><label>Offer type<select name="kind" aria-label="Offer type"><option value="rent">For rent</option><option value="sale">For sale</option></select></label><label>Category<select name="category" aria-label="Category">${session.categories.map(c=>option(c,"")).join("")}</select></label></div>
    <div class="fields"><label><span id="price-label">Daily price (₹)</span><input type="number" name="price" min="1" max="1000000" step=".01" required></label><label id="deposit-label">Deposit (₹)<input type="number" name="deposit" value="0" min="0" max="1000000" step=".01" required></label></div>
    <label>Public pickup landmark and city<input name="area" maxlength="60" minlength="2" required placeholder="e.g. Cubbon Park Metro entrance, Bengaluru"></label>
    <label>Description<textarea name="description" minlength="10" maxlength="1200" required></textarea></label>
    <label>Activity or occasion tags<input name="tags" minlength="2" maxlength="240" placeholder="e.g. travel, photography, filmmaking" required></label>
    <label>Product photo<input type="file" name="image" accept="image/jpeg,image/png,image/webp" required></label>
    <span class="sub">JPEG, PNG or WebP, up to 4 MB.</span><div class="error" role="alert"></div><button class="btn wide" type="submit">Publish listing</button></form></section>`;
  const form=by("#new");
  form.elements.kind.onchange=e=>{
    const sale=e.target.value==="sale";
    by("#deposit-label").hidden=sale;form.elements.deposit.disabled=sale;by("#price-label").textContent=sale?"Sale price (₹)":"Daily price (₹)";
  };
  bindForm("#new",async form=>{
    const data=Object.fromEntries(new FormData(form)), file=data.image;
    if (file.size>4_000_000) throw new Error("Choose a photo smaller than 4 MB.");
    data.photo=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=()=>reject(new Error("Could not read the photo."));r.readAsDataURL(file);});
    delete data.image;
    data.price=Math.round(Number(data.price)*100);data.deposit=Math.round(Number(data.deposit||0)*100);
    const result=await api("/api/listings",data);
    notice("Listing published.");go("item/"+result.id);
  });
}
function dateLabel(value) {
  if (!value) return "";
  return new Intl.DateTimeFormat("en-IN",{day:"numeric",month:"short",year:"numeric",timeZone:"UTC"}).format(new Date(value+"T00:00:00Z"));
}
function displayRange(start,end) {return start===end ? dateLabel(start) : dateLabel(start)+" – "+dateLabel(end);}
async function detailPage(id,version) {
  const {item,related,reserved}=await api("/api/listings/"+id);
  if(version!==routeVersion)return;
  const rental=item.kind==="rent", own=session.user?.id===item.owner;
  const firstDate=filters.start || session.today, lastDate=filters.end || firstDate;
  const disabled=(!rental && !item.available) || own || session.mode==="unconfigured";
  main.innerHTML=`<section class="page"><a class="back" href="#browse">← Explore listings</a><div class="detail"><div class="detail-photo"><img src="${esc(item.photo)}" alt="${esc(item.title)}"></div><div>
    ${typeTag(item)} <span class="sub"> · ${esc(item.category)}</span><h1 class="detail-title">${esc(item.title)}</h1><div class="detail-price">${money(item.price)}${rental?" <small>/ day</small>":""}</div>
    <p class="card-loc">${pin} ${esc(item.area)} · ${esc(item.owner_name)}${item.demo_owner?" · Sample listing":item.owner_verified?" · Email verified":""}</p>${mapLink(item.area)}<p>${esc(item.description)}</p>
    <form class="checkout panel form-stack" id="checkout">${rental?`<div class="fields"><label>First rental day<input type="date" name="start" min="${session.today}" value="${esc(firstDate)}" required></label><label>Last rental day<input type="date" name="end" min="${esc(firstDate)}" value="${esc(lastDate)}" required></label></div>
    ${reserved.length?`<details><summary>Reserved dates</summary><p>${reserved.map(r=>displayRange(r.start,r.end)).join("<br>")}</p></details>`:""}
    <div class="line"><span id="days"></span><span id="subtotal"></span></div><div class="line"><span>Security deposit</span><span>${money(item.deposit)}</span></div>`:""}
    <div class="line total"><span>Total</span><span id="total">${money(item.price)}</span></div>
    ${rental?`<details><summary>Rental agreement</summary><p>${esc(session.terms)}</p></details><label class="check"><input type="checkbox" name="accepted" ${session.user?"required":""}> I accept the rental agreement.</label>`:""}
    <p class="sub">${labelMode(session.mode)}${session.mode==="rehearsal"?" · No money moves.":""}</p>
    <p class="error" role="alert"></p>${!session.user ? `<a class="btn wide" href="${loginLink("item/"+id)}">Sign in to ${rental?"book":"buy"}</a>` : `<button class="btn wide" type="submit" ${disabled?"disabled":""}>${own?"Your listing":(!rental && !item.available)?"Item reserved":session.mode==="rehearsal"?"Confirm local rehearsal":"Continue to Razorpay"}</button>`}</form></div></div>
    ${related.length?`<section class="related"><h2>Goes with this item</h2><div class="grid">${related.map(card).join("")}</div></section>`:""}</section>`;
  const form=by("#checkout");
  if(rental){
    const update=()=>{
      const start=form.elements.start.value,end=form.elements.end.value;
      form.elements.end.min=start || session.today;
      const days=(Date.parse(end)-Date.parse(start))/86400000+1;
      const valid=Number.isFinite(days)&&days>0;
      by("#days").textContent=valid?`${days} rental day${days===1?"":"s"}`:"Rental subtotal";
      by("#subtotal").textContent=valid?money(days*item.price):"—";
      by("#total").textContent=valid?money(days*item.price+item.deposit):"—";
    };
    form.elements.start.onchange=()=>{if(form.elements.end.value<form.elements.start.value)form.elements.end.value=form.elements.start.value;update();};
    form.elements.end.onchange=update;update();
  }
  if(!session.user || disabled){form.onsubmit=e=>e.preventDefault();return;}
  let key=crypto.randomUUID();
  form.onchange=()=>{key=crypto.randomUUID();};
  bindForm("#checkout",async form=>{
    const row=await api("/api/bookings",{listing:item.id,start:form.elements.start?.value,end:form.elements.end?.value,
      accepted:form.elements.accepted?.checked===true,mode:session.mode,request_key:key});
    go("activity");
    if(row.status==="pending") await openCheckout(row);
    else notice(row.mode==="rehearsal"?"Rehearsal confirmed. Your receipt is in My activity.":"See the booking in My activity.");
  });
}
function loadCheckoutLibrary() {
  if(window.Razorpay)return Promise.resolve();
  if(!checkoutLibrary) checkoutLibrary=new Promise((resolve,reject)=>{
    const tag=document.createElement("script");
    tag.src="https://checkout.razorpay.com/v1/checkout.js";
    tag.onload=resolve;tag.onerror=()=>{checkoutLibrary=null;tag.remove();reject(new Error("Could not load Razorpay. Resume checkout from My activity."));};
    document.head.appendChild(tag);
  });
  return checkoutLibrary;
}
async function openCheckout(row) {
  try {
    await loadCheckoutLibrary();
    const checkout=new window.Razorpay({key:row.key_id,amount:row.total,currency:"INR",order_id:row.gateway_order,
      name:"ShareSpace",description:row.title,prefill:{name:session.user.name,email:session.user.email},theme:{color:"#203c32"},
      handler:async response=>{
        try {const result=await api("/api/bookings/"+row.id+"/verify",response);notice(result.status==="review"?"Payment captured. The booking needs administrator review.":"Razorpay test payment verified.");}
        catch(e){notice(e.message);}
        go("activity");
      },
      modal:{ondismiss:()=>notice("Checkout closed. Payment status is available in My activity.")}});
    checkout.on("payment.failed",()=>notice("Payment failed. You can retry from My activity."));
    checkout.open();
  } catch(e){notice(e.message);}
}
function mapLink(area){
  const url="https://www.google.com/maps/search/?api=1&query="+encodeURIComponent(area);
  return `<a class="link" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open pickup point in Maps ↗</a>`;
}
function pickupControls(row){
  if(row.status!=="confirmed")return "";
  if(row.collected)return "<p>Buyer confirmed collection.</p>";
  const buyer=session.user.id===row.buyer;
  const seller=session.user.id===row.owner || (session.user.admin && row.demo_owner && !buyer);
  const proposedByMe=row.proposed_by===(buyer?row.buyer:row.owner);
  const status=row.slot?`${row.agreed?"Agreed":"Proposed"} pickup · ${esc(row.slot.replace("T"," "))} IST`:"Choose a pickup time together.";
  if(!buyer && !seller)return `<p>${status}</p>`;
  return `<form class="pickup-form form-stack" data-id="${row.id}" data-revision="${row.revision}"><p>${status}</p>
    <label>Suggest a time (India) <input type="datetime-local" name="slot" required ${row.start?`value="${esc(row.start)}T12:00"`:""}></label>
    <button class="secondary" value="propose">Propose pickup time</button>
    ${row.slot && !row.agreed && !proposedByMe?'<button class="btn" value="accept" formnovalidate>Accept proposed time</button>':""}
    ${row.agreed && buyer?'<button class="btn" value="collect" formnovalidate>I collected the item</button>':""}
    <div class="error" role="alert"></div></form>`;
}
function orderCard(row, admin=false) {
  const buyer=row.buyer===session.user.id;
  const mayReturn=(admin || row.owner===session.user.id) && row.kind==="rent" && row.status==="confirmed";
  return `<article class="record"><div class="record-head"><h3>${esc(row.title)}</h3><span class="pill">${esc(statuses[row.status] || row.status)}</span></div>
    <p class="sub">${labelMode(row.mode)} · ${row.kind==="rent"?"Rental":"Purchase"} · ${buyer?"Your booking":esc(row.buyer_name)}</p>
    ${row.start?`<p>${displayRange(row.start,row.end)} · ${row.days} day${row.days===1?"":"s"}</p>`:""}
    <p><strong>${money(row.total)}</strong>${row.deposit ? ` including ${money(row.deposit)} deposit`:""} · Pickup at ${esc(row.area)}</p>${mapLink(row.area)}${pickupControls(row)}
    <details><summary>Receipt and booking details</summary><p>Booking <code>${esc(row.id)}</code><br>
    ${row.gateway_order?`Razorpay order <code>${esc(row.gateway_order)}</code><br>`:""}
    ${row.payment?`${row.mode==="rehearsal"?"Rehearsal reference":"Razorpay payment"} <code>${esc(row.payment)}</code><br>`:""}
    ${row.terms?`Rental agreement accepted · ${esc(row.terms)}<br>`:""}
    ${row.mode==="rehearsal"?"This local rehearsal uses simulated funds.":""}</p></details>
    ${row.status==="pending" ? '<p class="sub">Inventory is held for 15 minutes from checkout creation.</p>' : ""}
    ${row.status==="review" ? '<p class="error">Captured payment requires administrator review before handover.</p>' : ""}
    ${buyer && row.mode==="razorpay_test" && row.status==="pending" ? `<button class="btn" data-resume="${row.id}">Resume checkout</button>`:""}
    ${buyer && row.mode==="razorpay_test" && ["pending","expired"].includes(row.status) ? `<button class="secondary" data-sync="${row.id}">Check payment status</button>`:""}
    ${mayReturn?`<button class="secondary" data-return="${row.id}">Confirm item returned</button>`:""}</article>`;
}
function bindOrderActions(orders) {
  main.querySelectorAll(".pickup-form").forEach(form=>form.onsubmit=async e=>{
    e.preventDefault();
    const button=e.submitter;button.disabled=true;
    try{
      await api("/api/bookings/"+form.dataset.id+"/pickup",{action:button.value,slot:form.elements.slot.value,revision:Number(form.dataset.revision)});
      await route(false);
    }catch(err){form.querySelector(".error").textContent=err.message;}finally{button.disabled=false;}
  });
  main.querySelectorAll("[data-resume]").forEach(b=>b.onclick=()=>openCheckout(orders.find(r=>r.id===b.dataset.resume)));
  for(const [key,action] of [["sync","reconcile"],["return","return"]]){
    main.querySelectorAll("[data-"+key+"]").forEach(b=>b.onclick=async()=>{
      b.disabled=true;
      try{
        await api("/api/bookings/"+b.dataset[key]+"/"+action,{});
        notice(action==="return"?"Item marked returned.":"Payment status refreshed.");await route(false);
      }catch(e){notice(e.message);}finally{b.disabled=false;}
    });
  }
}
async function activityPage(version) {
  const {orders,listings}=await api("/api/activity");
  if(version!==routeVersion)return;
  main.innerHTML=`<section class="page"><h1 class="page-title">My activity</h1><div class="section-title"><h2>Bookings &amp; purchases</h2><button id="refresh-activity" class="secondary">Refresh activity</button></div>
    ${orders.length?orders.map(o=>orderCard(o)).join(""):'<div class="panel"><p>Your bookings, purchases and incoming orders will appear here.</p><a class="link" href="#browse">Explore listings</a></div>'}
    <div class="section-title"><h2>Your listings</h2><a class="link" href="#new">List an item</a></div>
    ${listings.length?listings.map(i=>`<div class="admin-row"><span>${i.hidden?esc(i.title):`<a class="link" href="#item/${i.id}">${esc(i.title)}</a>`} · ${money(i.price)}${i.kind==="rent"?"/day":""}</span><span class="pill">${i.hidden?"Hidden":"Published"}</span></div>`).join(""):'<p class="sub">You have no listings yet.</p>'}</section>`;
  by("#refresh-activity").onclick=()=>route(false);
  bindOrderActions(orders);
}
async function adminPage(version) {
  const {users,listings,orders}=await api("/api/admin");
  if(version!==routeVersion)return;
  main.innerHTML=`<section class="page"><h1 class="page-title">Administrator</h1><div class="section-title"><h2>User review</h2></div>
    ${users.map(u=>`<div class="admin-row"><span>${esc(u.name)} · ${esc(u.email)}</span><span>${u.verified?"Email verified":"Unverified email"}</span></div>`).join("")}
    <div class="section-title"><h2>Listing moderation</h2></div>${listings.map(i=>`<div class="admin-row"><span>${esc(i.title)} · ${esc(i.owner_name)}</span><button class="secondary" data-update="listings/${i.id}" data-value="${i.hidden?0:1}">${i.hidden?"Publish":"Hide"}</button></div>`).join("")}
    <div class="section-title"><h2>Bookings &amp; transactions</h2></div>${orders.length?orders.map(o=>orderCard(o,true)).join(""):'<p class="sub">No transactions yet.</p>'}</section>`;
  bindOrderActions(orders);
  main.querySelectorAll("[data-update]").forEach(b=>b.onclick=async()=>{
    b.disabled=true;
    try{await api("/api/admin/"+b.dataset.update,{enabled:b.dataset.value==="1"});await route(false);}
    catch(e){notice(e.message);b.disabled=false;}
  });
}
async function route(scroll=true) {
  const version=++routeVersion;
  const [section,rawQuery]=location.hash.slice(1).split("?");
  const path=section||"browse";
  try {
    session=await api("/api/session");
    if(version!==routeVersion)return;
    updateNav(path.startsWith("item/")?"browse":path);
    const next=new URLSearchParams(rawQuery||"").get("next");
    if(["activity","account","new","admin"].includes(path) && !session.user){go("login?next="+path);return;}
    if(path==="browse") await loadBrowse(version);
    else if(/^item\/\d+$/.test(path))await detailPage(Number(path.split("/")[1]),version);
    else if(path==="login" || path==="register")authPage(path==="register",next);
    else if(path==="new")newPage();
    else if(path==="account")accountPage();
    else if(path==="activity")await activityPage(version);
    else if(path==="admin")await adminPage(version);
    else throw new Error("This page could not be found.");
    if(version===routeVersion && scroll===true)window.scrollTo(0,0);
    document.title=(by("h1")?.textContent || "Local marketplace")+" · ShareSpace";
  } catch(e) {
    if(version!==routeVersion)return;
    main.innerHTML=`<section class="form-page"><h1 class="page-title">Page unavailable</h1><p class="error">${esc(e.message)}</p><a href="#browse" class="secondary">Explore listings</a></section>`;
  }
}
window.addEventListener("hashchange",()=>route());
route();
