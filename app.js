const $=id=>document.getElementById(id),names=["Data","Style","Text","Layout","Export"];
let file,step=0,overlay,colors={};
const map=L.map("live").setView([9.1,8.7],6);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",{attribution:"© OpenStreetMap"}).addTo(map);
function go(k){step=k;document.querySelectorAll(".nav-tabs li").forEach((x,n)=>x.classList.toggle("active",n===k));
document.querySelectorAll(".tab-pane").forEach((x,n)=>x.classList.toggle("active",n===k));
$("back").hidden=k===0;$("nxt").hidden=k===4;$("nxt").textContent="Next: "+(names[k+1]||"");
$("sum").textContent="Layer: "+(file?file.name:"none")+" · Title: "+$("title").value+" · Format: "+$("fmt").value.toUpperCase()}
document.querySelectorAll(".nav-tabs a").forEach(a=>a.onclick=e=>{e.preventDefault();go(+a.dataset.k)});
$("back").onclick=()=>go(step-1);$("nxt").onclick=()=>go(step+1);$("f").onsubmit=e=>e.preventDefault();
async function pick(x){if(x&&!/\.(tiff?|zip|geojson|json)$/i.test(x.name)){$("s").textContent="Use a GeoTIFF, zipped shapefile or GeoJSON.";return}
file=x;colors={};$("cols").textContent="";$("dz").hidden=!!x;$("layer").value="";$("card").textContent="";if(overlay){overlay.remove();overlay=null}
if(!x){$("s").textContent="Add a layer.";checks();return}
const d=document.createElement("div");d.className="file";d.textContent=x.name+" ";
const b=document.createElement("button");b.type="button";b.className="btn btn-default btn-sm";b.textContent="Remove";b.onclick=()=>pick(null);d.append(b);$("card").append(d);$("s").textContent="Ready to preview.";checks();
if(/json$/i.test(x.name))try{overlay=L.geoJSON(JSON.parse(await x.text())).addTo(map);map.fitBounds(overlay.getBounds())}catch{$("s").textContent="Could not show this file on the live map."}}
$("layer").onchange=e=>pick(e.target.files[0]);
const z=$("dz");z.ondragover=e=>e.preventDefault();z.ondrop=e=>{e.preventDefault();pick(e.dataTransfer.files[0])};
function checks(){$("checks").textContent=[["Layer",file],["Title",$("title").value.trim()],["Write-up",$("writeup").value.trim()]].map(([n,v])=>(v?"✓ ":"✗ ")+n).join("  ")}
$("f").addEventListener("input",checks);
function swatches(list){const box=$("cols");box.textContent="";if(!list.length)return;
const h=document.createElement("label");h.className="control-label";h.textContent="Class colours (preview again to apply)";box.append(h);
for(const[n,c]of list){const r=document.createElement("div");r.className="crow";const p=document.createElement("input");p.type="color";p.value=c;p.oninput=()=>colors[n]=p.value;r.append(p," "+n);box.append(r)}}
async function draw(pre){const v=pre?"png":$("fmt").value,s=$("s");try{if(!file)throw Error("Add a layer first.");
const d=new FormData($("f"));for(const k of["title","legend_title"])if(!d.get(k))d.delete(k);
const a=$("aoi").files[0];if(file.size+(a?a.size:0)>4e6)throw Error("Files are over 4 MB together.");
d.set("file",file);if(a)d.set("aoi",a);d.set("colors",JSON.stringify(colors));d.set("preview",pre);d.set("fmt",v);s.textContent="Drawing…";
const r=await fetch("/api/map",{method:"POST",body:d});
if(!r.ok){const t=await r.text();let m=t;try{m=JSON.parse(t).detail}catch{}throw Error(m)}
swatches(JSON.parse(decodeURIComponent(r.headers.get("X-Classes")||"%5B%5D")));
const u=URL.createObjectURL(await r.blob());s.textContent=decodeURIComponent(r.headers.get("X-Warnings")||"")||"Done.";
if(pre){$("i").src=u;$("pop").hidden=false}else Object.assign(document.createElement("a"),{href:u,download:"map."+v}).click()}catch(x){s.textContent=x.message}}
$("go").onclick=()=>draw(true);$("dl").onclick=()=>draw(false);$("close").onclick=()=>$("pop").hidden=true;
$("aoi").onchange=e=>$("aoi_name").value=e.target.files[0]?.name||"";checks();
