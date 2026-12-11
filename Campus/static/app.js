const headers = () => ({ "X-Role": document.querySelector("#role-select").value });
const $ = (s) => document.querySelector(s);
function toast(message) {
  const el = $("#toast"); el.textContent = message; el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 2600);
}
function switchView(view) {
  document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach(v => v.classList.remove("active"));
  $(`#${view}-view`).classList.add("active");
  document.querySelector(`[data-view="${view}"]`)?.classList.add("active");
  const titles = { overview:"Overview", students:"Student directory", readiness:"Skills & readiness", interventions:"Action plans", assistant:"Insight assistant" };
  $("#page-title").textContent = titles[view];
  if (view === "students") loadStudents();
}
document.querySelectorAll(".nav-item,[data-go]").forEach(el => el.addEventListener("click", () => switchView(el.dataset.view || el.dataset.go)));

async function loadDashboard() {
  const data = await fetch("/api/dashboard").then(r => r.json());
  $("#metric-total").textContent = data.total_students;
  $("#metric-placed").textContent = data.placed;
  $("#metric-rate").textContent = `${data.placement_rate}%`;
  $("#metric-skills").textContent = `${data.skill_coverage}%`;
  $("#metric-skills-note").textContent = `Across ${data.branch_count} academic branches`;
  $("#skill-coverage").textContent = `${data.skill_coverage}%`;
  $("#skill-coverage-bar").style.width = `${data.skill_coverage}%`;
  $("#internship-coverage").textContent = `${data.internship_coverage}%`;
  $("#internship-coverage-bar").style.width = `${data.internship_coverage}%`;
  $("#branch-count").textContent = `${data.branch_count} branches`;
  const chart = $("#branch-chart"); chart.innerHTML = "";
  const maxRate = Math.max(1, ...data.branches.map(b => b.rate));
  data.branches.forEach(b => {
    const height = Math.max(8, b.rate / maxRate * 100);
    chart.insertAdjacentHTML("beforeend", `<div class="bar-col"><div class="bar-value">${b.rate}%</div><div class="bar-track"><div class="bar" style="height:${height}%"></div></div><label title="${b.branch}">${b.branch}</label><small>${b.placed} of ${b.total}</small></div>`);
  });
  $("#branch-summary").textContent = `${data.placed} placed of ${data.total_students} tracked students`;
  $("#branch-table").innerHTML = data.branches.map(b => `<div class="branch-row"><strong>${b.branch}</strong><span>${b.placed} / ${b.total} students</span><div class="mini-track"><i style="width:${b.rate}%"></i></div><b>${b.rate}%</b></div>`).join("");
}

async function loadStudents(query="") {
  const rows = await fetch(`/api/students?q=${encodeURIComponent(query)}`, {headers:headers()}).then(r => r.json());
  const list = $("#student-list"); list.innerHTML = "";
  rows.forEach(s => {
    const b = document.createElement("button"); b.className = "student-row";
    b.innerHTML = `<div class="student-avatar">${s.name.split(" ").map(x=>x[0]).join("").slice(0,2)}</div><div><strong>${s.name}</strong><small>${s.registration_id} · ${s.branch}</small></div><span class="status-pill">${s.cohort}</span>`;
    b.onclick = () => loadProfile(s.student_id);
    list.appendChild(b);
  });
}
let searchTimer;
$("#student-search").addEventListener("input", e => { clearTimeout(searchTimer); searchTimer=setTimeout(()=>loadStudents(e.target.value),180); });
document.addEventListener("keydown", e => { if(e.key==="/" && document.activeElement.tagName !== "INPUT"){e.prevent(); $("#student-search")?.focus();} });

async function loadProfile(id) {
  const r = await fetch(`/api/students/${id}`, {headers:headers()});
  if(!r.ok){toast("Student not found");return;}
  const s = await r.json();
  let score = s.readiness?.score ?? 0;
  const comps = s.readiness?.components || {};
  const prediction = await fetch(`/api/students/${id}/prediction`, {headers:headers()}).then(r=>r.json());
  const academics = s.academics[0];
  const latest = s.outcomes[0];
  $("#profile-panel").innerHTML = `
    <div class="profile-head"><div class="student-avatar">${s.name.split(" ").map(x=>x[0]).join("").slice(0,2)}</div><div><h2>${s.name}</h2><p>${s.registration_id} · ${s.branch} · Cohort ${s.cohort}</p></div><div class="profile-score"><div class="score-ring" style="background:conic-gradient(#3d67f1 0 ${score}%,#edf0f5 ${score}% 100%)"><span>${score}</span></div><small>PRI</small></div></div>
    <div class="profile-section"><h3>Academic & placement evidence</h3><div class="detail-grid">
      <div class="detail-box"><span>CGPA</span><strong>${academics?.cgpa ?? "Not recorded"}</strong></div>
      <div class="detail-box"><span>Assessment</span><strong>${academics?.exam_score ?? "Not recorded"}</strong></div>
      <div class="detail-box"><span>Placement status</span><strong>${latest?.status ?? "Not recorded"}</strong></div>
    </div></div>
    <div class="profile-section"><h3>PRI components</h3><div class="detail-grid">${Object.entries(comps).map(([k,v])=>`<div class="detail-box"><span>${k}</span><strong class="${v==null?'missing':''}">${v??"Not recorded"}</strong></div>`).join("")}</div></div>
    <div class="profile-section"><h3>Recorded skills</h3><div class="skill-chips">${s.skills.length?s.skills.map(x=>`<span class="skill-chip">${x.skill} · ${x.proficiency}/5</span>`).join(""):'<span class="missing">No skills recorded</span>'}</div></div>
    <div class="profile-prediction">${prediction.available?`<strong>ML placement estimate: ${Math.round(prediction.probability*100)}%</strong><br><small>${prediction.caveat} · ${prediction.model_version}</small>`:`<strong>Prediction unavailable</strong><br><small>${prediction.reason}</small>`}</div>`;
  $("#gap-student").value = s.student_id;
}

$("#train-btn").onclick = async () => {
  const r=await fetch("/api/model/train",{method:"POST",headers:headers()});
  const d=await r.json(); toast(r.ok?"Model trained successfully":d.detail);
};
$("#upload-input").onchange = async e => {
  if(!e.target.files[0]) return;
  const fd=new FormData(); fd.append("file",e.target.files[0]);
  const r=await fetch("/api/upload",{method:"POST",headers:headers(),body:fd}); const d=await r.json();
  toast(r.ok?`Imported ${d.accepted} records; ${d.rejected} rejected`:d.detail);
  loadDashboard(); loadStudents();
};
$("#export-btn").onclick = () => {
  const a=document.createElement("a"); a.href="/api/exports/csv"; a.download="placement_report.csv"; a.click();
};
$("#export-pdf-btn").onclick = () => {
  const a=document.createElement("a"); a.href="/api/exports/pdf"; a.download="placement_report.pdf"; a.click();
};
$("#export-menu-btn").onclick = () => $("#export-menu-btn").parentElement.classList.toggle("open");
document.addEventListener("click", e => {
  const menu = document.querySelector(".export-menu");
  if (menu && !menu.contains(e.target)) menu.classList.remove("open");
});
$("#gap-btn").onclick = async () => {
  const id=$("#gap-student").value.trim(); const role=$("#gap-role").value;
  if(!id){toast("Enter a student ID");return;}
  const r=await fetch(`/api/students/${encodeURIComponent(id)}/gaps?role=${encodeURIComponent(role)}`,{headers:headers()});
  const d=await r.json(); if(!r.ok){toast(d.detail);return;}
  $("#gap-results").innerHTML=d.gaps.length?d.gaps.map(g=>`
    <div class="gap-row"><strong>${g.skill}</strong><div><div class="gap-track"><div class="gap-fill" style="width:${Math.min(100,(g.recorded||0)/5*100)}%"></div></div></div><span class="${g.gap?'gap-bad':'gap-good'}">${g.recorded==null?"Not recorded":`${g.recorded}/5 · ${g.gap} gap`}</span></div>`).join(""):'<p>No role requirements found.</p>';
};
$("#intervention-form").onsubmit = async e => {
  e.preventDefault(); const data=Object.fromEntries(new FormData(e.target));
  const r=await fetch("/api/interventions",{method:"POST",headers:{...headers(),"Content-Type":"application/json"},body:JSON.stringify(data)});
  const d=await r.json(); toast(r.ok?"Recommendation submitted for approval":d.detail);
  if(r.ok)e.target.reset();
};
$("#ask-form").onsubmit = async e=>{
  e.preventDefault(); const input=$("#ask-input"); const question=input.value;
  $("#chat-thread").insertAdjacentHTML("beforeend",`<div class="user-message">${question.replace(/</g,"&lt;")}</div>`); input.value="";
  const r=await fetch("/api/ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({question})}); const d=await r.json();
  $("#chat-thread").insertAdjacentHTML("beforeend",`<div class="assistant-message">${d.answer}<br><small style="color:#9299a7">Sources: ${d.citations.join("; ")}</small></div>`);
};

loadDashboard();
