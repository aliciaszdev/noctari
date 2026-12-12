"use strict";

const ui = {
  info:null, revision:null, route:null, generation:0, dirty:false, renderUrl:null,
  activeJob:null, toast:null, focusSearch:false,
};
const $ = id => document.getElementById(id);
const numberFormats = Object.fromEntries(Object.entries(languages).map(([key,locale])=>[key,new Intl.NumberFormat(locale)]));
const fmt = {format:value=>numberFormats[language].format(value)};
const sections = [
  ["inicio","Panel general","home"],["catalogo","Catálogo","book"],["incidencias","Incidencias","alert"],
  ["borradores","Borradores","edit"],["relaciones","Relaciones","link"],["auditorias","Auditorías","audit"],
  ["publicacion","Preparación editorial","publish"],
];
const labels = {
  extracted:"Extraído", review_pending:"Pendiente de cotejo", contrasted:"Contrastado", blocked:"Bloqueado",
  partial:"Parcial", pending:"Pendiente", proposed:"Propuesta", ambiguous:"Ambigua", documentary:"Documental",
  critical:"Crítica", high:"Alta", medium:"Media", low:"Baja", informative:"Informativa",
  eligible:"Apto documentalmente", excluded:"Excluido", confirmed:"Confirmada",
  official:"Oficial", third_party:"Terceros", homebrew:"Homebrew", variant:"Variante personal",
  proposal:"Propuesta sobre fuente", hidden:"Oculto", inactive:"Desactivado", archived:"Archivado",
  draft:"Borrador", discarded:"Descartado", document:"Documento", equipment:"Equipamiento",
  structured:"Estructurado", reconstructed:"Reconstruido", candidate:"Candidato", found:"Localizado",
  inferred:"Inferido", documented:"Documentado", observed:"Observado", contextual:"Contextual",
  preparation_status:"Preparación pendiente", incomplete_or_unmodelled:"Campos incompletos o sin modelo",
  open_critical_or_high:"Incidencias altas o críticas", required_fields_unverified:"Campos requeridos sin cotejar",
  identity_unconfirmed:"Identidad pendiente", dependencies_unconfirmed:"Dependencias pendientes",
  origin_version:"Versión de origen", documentary_owner:"Propietario documental",
  linked_unconfirmed:"Vínculo pendiente", staged_unconfirmed:"Cotejo del propietario pendiente",
  requirements_present:"Requisitos estructurales presentes", fields_contrasted:"Campos contrastados",
  not_assessed:"Sin evaluar", PASS:"Superado", FAIL:"Fallido", WARNING:"Aviso", SKIPPED:"Omitido",
  MANUAL_REVIEW:"Revisión manual", EXECUTED:"Ejecutado", SUPERSEDED:"Sustituido",
};
const label = value => labels[value] ?? value ?? "Sin dato";
const count = n => numberFormats[language].format(n ?? 0);
const sectionName = name => sections.find(s => s[0]===name)?.[1] ??
  ({expediente:"Expediente documental",identidad:"Identidad canónica",editor:"Editor de borrador",clases:"Cobertura de clases",
    fichas:"Biblioteca",ficha:"Ficha",traducciones:"Traducciones",glosario:"Glosario",cotejo:"Cotejo documental",
    normalizaciones:"Normalización",ayuda:"Primeros pasos",fuente:"Fuente local"})[name] ?? "Studio";
const cat = key => ui.info?.categories[key] || label(key);
const book = key => ui.info?.books[key] || key || "Sin manual";
const short = value => String(value || "").slice(0,12);
const day = value => value ? new Date(value).toLocaleString(languages[language],{dateStyle:"medium",timeStyle:"short"}) : "Sin ejecución";
const pref = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem("noctari."+key)) ?? fallback; } catch { return fallback; }
};
const remember = (key, value) => {
  try { localStorage.setItem("noctari."+key,JSON.stringify(value)); } catch {}
};

function h(tag, props={}, ...children) {
  const node = document.createElement(tag);
  for (const [k,v] of Object.entries(props)) {
    if (v===null || v===undefined || v===false) continue;
    if (k==="class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2),v);
    else if (k==="value" || k==="checked") node[k]=v;
    else if (["aria-label","placeholder","title","alt"].includes(k)&&typeof v==="string") localAttribute(node,k,v);
    else if (v===true) node.setAttribute(k,"");
    else node.setAttribute(k,v);
  }
  node.append(...children.flat(Infinity).filter(x=>x!==null && x!==undefined && typeof x!=="boolean")
    .map(x=>x instanceof Node ? x : uiText(x)));
  if ("value" in props) node.value=props.value;
  return node;
}

function icon(id) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns,"svg");
  svg.setAttribute("class","glyph");
  svg.setAttribute("aria-hidden","true");
  const use = document.createElementNS(ns,"use");
  use.setAttribute("href","/icons.svg#"+id);
  svg.append(use);
  return svg;
}

function href(page, params={}) {
  const query = new URLSearchParams(Object.entries(params).filter(([,v])=>v!==undefined && v!==null && v!==""));
  return "#"+page+(query.size ? "?"+query : "");
}
const link = (name,title,params={},cls="") => h("a",{href:href(name,params),class:cls},title);
const act = (title,fn,cls="",glyph) => h("button",{type:"button",class:cls,onclick:async event => {
  try { await fn(event); } catch (error) { notify(error.message,true); }
}},glyph && icon(glyph),title);
const external = (url,title) => h("a",{class:"button",href:url,target:"_blank",rel:"noopener"},title,icon("external"));
const chip = (title,style="") => h("span",{class:"chip "+style},title);
const styleFor = value => ["critical","FAIL","blocked","Bloqueada"].includes(value) ? "critical" :
  ["high","medium","WARNING","review_pending","pending","ambiguous","MANUAL_REVIEW"].includes(value) ? "warning" :
  ["PASS","eligible","confirmed","contrasted"].includes(value) ? "good" : "";
const status = key => chip(label(key),styleFor(key));
const fieldLabel = (labelText, control, full=false) => h("label",{class:"form-label"+(full?" span":"")},labelText,control);
const input = (name,value="",params={}) => h("input",{name,value,...params});
const select = (name,values,value="",params={}) => h("select",{name,value,...params},
  values.map(([key,text])=>h("option",{value:key},text)));
const opt = (title, values) => [["",title],...Object.entries(values)];
const reasonInput = (name="reason") => h("textarea",{name,required:true,placeholder:"Describe qué comprobaste y con qué evidencia."});
const bookField = (value) => h("span",{class:"book-code"},value.toUpperCase());
const empty = text => h("p",{class:"empty"},text);
const notice = text => h("p",{class:"notice"},text);

function notify(text,error=false) {
  clearTimeout(ui.toast);
  const target=$("toast");
  setUiText(target,text);
  target.className="toast"+(error?" critical":"");
  target.hidden=false;
  ui.toast=setTimeout(()=>target.hidden=true,6500);
}

async function request(path,params={},data) {
  const url = new URL(path,location.origin);
  Object.entries(params).forEach(([key,value])=>{
    if (value!==undefined && value!==null && value!=="") url.searchParams.set(key,value);
  });
  const response = await fetch(url,data===undefined ? {} : {
    method:"POST",headers:{"Content-Type":"application/json","X-Studio-Token":ui.info.token},
    body:JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error||"Falló la operación local.");
  return result;
}

function heading(title,body,actions=[]) {
  return h("div",{class:"page-head"},h("div",{},h("h1",{},title),body && h("p",{class:"lead"},body)),
           actions.length ? h("div",{class:"actions"},actions) : null);
}

function panel(title,subtitle,body,action=null,cls="") {
  return h("section",{class:"panel "+cls},h("header",{class:"panel-head"},
    h("div",{},h("h2",{},title),subtitle && h("p",{class:"lead"},subtitle)),action),body);
}

function table(head,rows,labelText="Resultados") {
  if (!rows.length) return empty("No hay registros con esos filtros.");
  return h("div",{class:"table-wrap",tabindex:0,role:"region","aria-label":labelText},
    h("table",{},h("thead",{},h("tr",{},head.map(x=>h("th",{scope:"col"},x)))),
      h("tbody",{},rows.map(row=>h("tr",{},row.map(x=>h("td",{},x??"—")))))));
}

function valueTree(value, level=0) {
  if (value===undefined || value===null) return h("span",{class:"muted"},"Sin dato");
  if (typeof value==="boolean") return document.createTextNode(value?"Sí":"No");
  if (typeof value!=="object") return document.createTextNode(String(value));
  const entries = Array.isArray(value)?value.map((v,i)=>[i,v]):Object.entries(value);
  if (!entries.length) return h("span",{class:"muted"},"Vacío");
  if (level>5) return h("span",{class:"muted"},"Estructura anidada");
  const list=h("ul",{class:"tree"},entries.slice(0,250).map(([k,v])=>h("li",{},
    !Array.isArray(value) && h("strong",{},k.replaceAll("_"," ")+" · "),valueTree(v,level+1))));
  return entries.length>5 ? h("details",{},h("summary",{},count(entries.length)+" elementos"),list) : list;
}

function metric(title,value,target,params,detail,cls="") {
  return link(target,h("div",{class:"metric-body"},h("div",{class:"metric-title"},h("span",{},title),icon("arrow")),
      h("strong",{class:cls},value),h("small",{class:"muted"},detail)),params,"metric");
}

function smallRow(name,value,to,params={},tone="") {
  return h("div",{class:"mini-row"},tone && h("span",{class:"dot "+tone}),link(to,name,params),
    h("strong",{class:tone},typeof value==="string"?value:count(value)),icon("arrow"));
}

async function dashboard(container) {
  const d=await request("/api/dashboard",{revision:ui.revision});
  const books=d.books;
  const max=Math.max(1,...books.map(b=>b.candidates));
  const bar = value => {
    const fill=h("span");
    fill.style.width=(100*value/max)+"%";
    return h("span",{class:"bar","aria-hidden":"true"},fill);
  };
  const manualTable=table(["Manual","Págs. leídas","Candidatos"],books.map(b=>[
    link("catalogo",h("span",{class:"book-name"},bookField(b.source_id),book(b.source_id)),{manual:b.source_id,area:"documentary"},"row-link"),
    h("span",{class:"state-line"},b.pages===b.expected && h("span",{class:"good"},icon("check")),count(b.pages)+" / "+count(b.expected)),
    h("span",{class:"state-line"},count(b.candidates),bar(b.candidates)),
  ]),"Cobertura física por manual");
  const audit=d.audit;
  const auditBox=panel("Última auditoría",null,h("div",{class:"panel-body audit-card"},
    audit ? [h("div",{class:"state-line"},h("strong",{},audit.suite),status(audit.dictamen)),
      h("p",{class:"meta"},day(audit.created_utc)),h("div",{class:"actions"},link("auditorias","Consultar controles",{run:audit.run_id},"button"))] :
      empty("Esta revisión no tiene una auditoría local.")));
  const issueList=panel("Incidencias abiertas","Por gravedad documental",h("div",{class:"panel-body"},
    ["critical","high","medium","low","informative"].filter(s=>d.severity[s]).map(s=>smallRow(
      {critical:"Críticas",high:"Altas",medium:"Medias",low:"Bajas",informative:"Informativas"}[s],
      d.severity[s],"incidencias",{severity:s},styleFor(s))),
    !Object.keys(d.severity).length && empty("No hay incidencias abiertas.")));
  const groups=d.coverage;
  const categoryRows=Object.entries(d.categories).sort((a,b)=>b[1]-a[1]);
  const categories=panel("Cobertura por categoría",groups.length?"Coincidencias con los índices de referencia":"Candidatos de la revisión",
    table(["Categoría","Candidatos","Coincidencias del índice"],categoryRows.map(([key,n])=>{
      const entries=groups.filter(r=>r.category===key);
      const population=entries.reduce((sum,r)=>sum+(r.index_population||0),0);
      const hits=entries.reduce((sum,r)=>sum+(r.population_matches||0),0);
      return [link("catalogo",cat(key),{category:key,area:"documentary"},"row-link"),count(n),
              population?count(hits)+" / "+count(population):"Desconocidas"];
    }),"Cobertura especializada"),link("clases","Diagnóstico de clases",{},"button"));
  container.replaceChildren(heading("Panel general","Cobertura, calidad y trabajo pendiente de la revisión documental.",
    [link("incidencias",[icon("alert"),"Revisar incidencias"],{severity:"critical"},"button primary")]),
    h("div",{class:"metrics"},
      metric("Entidades canónicas",count(d.canonical),"catalogo",{area:"canonical"},"Catálogo activo"),
      metric("Candidatos documentales",count(d.candidates),"catalogo",{area:"documentary"},"Revisión seleccionada"),
      metric("Manuales",count(books.length),"catalogo",{area:"documentary"},"Consulta por ejemplar"),
      metric("Aptos documentales",d.validity.run_id?count(d.validity.eligible.length):"—","publicacion",{},"Evaluación de preparación","good")),
    h("div",{class:"overview"},
      h("div",{class:"stack"},panel("Cobertura por manual","Páginas físicas y candidatos de esta revisión",manualTable),
        categories),
      h("div",{class:"stack"},issueList,auditBox,
        panel("Estado de revisión",null,h("div",{class:"panel-body"},
          smallRow("Pendientes de cotejo",d.pending,"catalogo",{status:"pending",area:"documentary"}),
          smallRow("Parciales",d.partial,"catalogo",{status:"partial",area:"documentary"}),
          smallRow("Bloqueados",d.blocked,"catalogo",{status:"blocked",area:"documentary"}),
          smallRow("Identidades propuestas",d.proposed,"catalogo",{identity:"proposed",area:"documentary"}),
          smallRow("Identidades ambiguas",d.ambiguous,"catalogo",{identity:"ambiguous",area:"documentary"}))))));
}

function catalogue(container, params, review=false) {
  const area=review?"issues":params.get("area")||pref("catalogArea","documentary");
  if (!review) remember("catalogArea",area);
  const key="filters."+area;
  const filters={...pref(key,{}),...Object.fromEntries(params)};
  if (params.get("area") || review && params.size) {
    for (const filter of ["q","manual","category","lang","level","status","identity","severity","scope","version","kind","availability"]) {
      if (!params.has(filter) && params.size>(params.has("area")?1:0)) filters[filter]="";
    }
  }
  let page=1, latest=0, timer;
  const output=h("div");
  const form=h("form",{class:"filters"});
  const q=input("q",filters.q||"",{type:"search",placeholder:review?"Nombre, campo o incidencia":"Nombre en español o inglés",autocomplete:"off"});
  form.append(fieldLabel("Buscar",q),
    fieldLabel("Manual",select("manual",opt("Todos los manuales",ui.info.books),filters.manual||"")),
    fieldLabel("Categoría",select("category",opt("Todas las categorías",ui.info.categories),filters.category||"")),
    area==="canonical" ? fieldLabel("Procedencia",select("scope",opt("Cualquier procedencia",
       {official:"Oficial",third_party:"Terceros",homebrew:"Homebrew"}),filters.scope||"")) :
      fieldLabel("Revisión",select("status",opt("Todos los estados",
       {extracted:"Extraído",pending:"Pendiente de cotejo",partial:"Parcial",blocked:"Bloqueado",contrasted:"Contrastado"}),filters.status||"")),
    fieldLabel("Idioma",select("lang",opt("Ambos idiomas",{es:"Español",en:"Inglés"}),filters.lang||"")));
  const extra=h("details",{class:"filter-extra"},h("summary",{},icon("filter")," Más filtros"),
    h("div",{class:"form-grid"},fieldLabel("Nivel",input("level",filters.level||"",{type:"number",min:0,max:20})),
      area==="canonical"?fieldLabel("Versión",input("version",filters.version||"",{type:"number",min:1})):
        [fieldLabel("Identidad",select("identity",opt("Cualquier identidad",
         {proposed:"Propuesta",ambiguous:"Ambigua",pending:"Pendiente",documentary:"Documental"}),filters.identity||"")),
         fieldLabel("Gravedad abierta",select("severity",opt("Cualquier gravedad",
         {critical:"Crítica",high:"Alta",medium:"Media",low:"Baja",informative:"Informativa"}),filters.severity||"")),
         fieldLabel("Tipo documental",select("kind",opt("Cualquier tipo",
         {entity:"Entidad",component:"Componente",revision:"Revisión",variant:"Variante",heading:"Encabezado",
          reference:"Referencia",fragment:"Fragmento"}),filters.kind||"")),
         fieldLabel("Disponibilidad",select("availability",opt("Toda la evidencia",
         {located:"Con localizadores",unlocated:"Sin localizadores"}),filters.availability||""))],
      act("Limpiar filtros",()=>{ form.reset(); [...form.elements].forEach(e=>{ if(e.name)e.value=""; }); page=1; load(); })));
  extra.open=Boolean(filters.severity||filters.identity||filters.level||filters.version||filters.kind||filters.availability);
  form.append(extra);
  async function load() {
    const serial=++latest;
    const values=Object.fromEntries(new FormData(form));
    remember(key,values);
    output.setAttribute("aria-busy","true");
    try {
      const data=await request("/api/catalog",{revision:ui.revision,area,page,...values});
      if(serial!==latest||!output.isConnected) return;
      const columns=area==="canonical"?["Identidad","Categoría","Procedencia","Inglés"]:
        review?["Expediente","Incidencia","Gravedad","Manual y página","Estado"]:
        ["Registro","Categoría","Manual y página","Identidad","Estado"];
      const rows=data.rows.map(r=>area==="canonical" ? [
        link("identidad",r.name,{id:r.id},"row-link"),cat(r.category),label(r.scope),r.name_en,
      ]:review ? [
        link("cotejo",r.name,{id:r.id,issue:r.issue_id},"row-link"),
        h("div",{},issueNames[r.code]||"Dato pendiente de cotejo"),status(r.severity),
        h("span",{},bookField(r.source_id),r.physical),h("div",{},status(r.status),
          r.decision&&h("p",{class:"meta"},reviewTitles[r.decision.action]||ui.info.issue_actions[r.decision.action])),
      ]:[
        link("expediente",r.name,{id:r.id},"row-link"),cat(r.category),
        h("span",{},bookField(r.source_id),r.physical),status(r.resolution),status(r.status),
      ]);
      const previous=act("Anterior",()=>{page--;load();});
      const next=act("Siguiente",()=>{page++;load();});
      previous.disabled=page<=1; next.disabled=page*data.limit>=data.total;
      output.replaceChildren(table(columns,rows),h("div",{class:"pagination"},
        h("span",{role:"status"},data.total ? count((page-1)*data.limit+1)+"–"+count(Math.min(page*data.limit,data.total))+
        " de "+count(data.total) : "0 resultados"),h("div",{class:"inline"},previous,next)));
    } catch (error) {
      if(serial===latest) output.replaceChildren(h("p",{class:"empty critical"},error.message));
    } finally { if(serial===latest) output.setAttribute("aria-busy","false"); }
  }
  form.addEventListener("submit",event=>{event.preventDefault();page=1;load();});
  form.addEventListener("input",()=>{page=1;clearTimeout(timer);timer=setTimeout(load,160);});
  const scope=review ? null : h("div",{class:"tabs"},
    [["documentary","Candidatos documentales"],["canonical","Identidades canónicas"]].map(([value,title])=>
      act(title,event=>{ event.currentTarget.setAttribute("aria-selected","true"); location.hash=href("catalogo",{area:value}); })));
  if (scope) scope.children[area==="canonical"?1:0].setAttribute("aria-selected","true");
  container.replaceChildren(heading(review?"Centro de incidencias":"Catálogo",
    review?"Consulta la lectura de origen y registra una decisión separada por incidencia.":"Explora registros por fuente, categoría, estado y nombres bilingües."),
    h("section",{class:"panel"},scope,form,output));
  load();
  if(ui.focusSearch){ui.focusSearch=false;q.focus();}
}

function makeTabs(names,selected,change) {
  return h("div",{class:"tabs",role:"tablist"},
    names.map(([key,text])=>h("button",{type:"button",role:"tab","aria-selected":String(selected===key),
      onclick:event=>{ [...event.currentTarget.parentElement.children].forEach(b=>b.setAttribute("aria-selected","false"));
        event.currentTarget.setAttribute("aria-selected","true"); change(key);
      }},text)));
}

function viewer(record) {
  const canvas=h("div",{class:"canvas",tabindex:0,"aria-label":"Página PDF, desplazable"});
  const note=h("div",{class:"viewer-note",role:"status"},"Cargando ejemplar local…");
  const page=input("physical",record.physical,{type:"number",min:1,max:1682});
  const zoom=input("zoom",100,{type:"range",min:45,max:220,step:5,"aria-label":"Zoom del PDF"});
  const zoomText=h("span",{class:"meta"},"100 %");
  const display=h("div",{class:"pdf-sheet"});
  let current={...record,bbox:record.bbox}, serial=0;
  function resize() {
    display.style.width=zoom.value+"%";
    zoomText.textContent=zoom.value+" %";
  }
  async function show(locator=current) {
    if (!locator?.physical) return;
    current={...record,...locator};
    page.value=current.physical;
    const ticket=++serial;
    note.textContent="Cargando ejemplar local…";
    const address=new URL("/api/pdf",location.origin);
    address.search=new URLSearchParams({revision:record.revision_id,source:current.source_id,
      physical:current.physical,quality:Number(zoom.value)>140?"high":"normal"});
    try {
      const response=await fetch(address);
      if (!response.ok) throw new Error((await response.json()).error);
      const size=response.headers.get("X-Page-Size").split(",").map(Number);
      const url=URL.createObjectURL(await response.blob());
      if(ticket!==serial||!canvas.isConnected){URL.revokeObjectURL(url);return;}
      if (ui.renderUrl) URL.revokeObjectURL(ui.renderUrl);
      ui.renderUrl=url;
      const image=h("img",{src:url,alt:book(current.source_id)+" · página física "+current.physical});
      const hit=current.bbox && h("span",{class:"pdf-hit","aria-hidden":"true"});
      if(hit){
        const [x0,y0,x1,y1]=current.bbox;
        Object.assign(hit.style,{left:(100*x0/size[0])+"%",top:(100*y0/size[1])+"%",
          width:(100*(x1-x0)/size[0])+"%",height:(100*(y1-y0)/size[1])+"%"});
        image.addEventListener("load",()=>{
          const target=hit.offsetTop-canvas.clientHeight*.33;
          canvas.scrollTo({top:Math.max(0,target),left:Math.max(0,hit.offsetLeft-canvas.clientWidth*.55)});
        },{once:true});
      }
      display.replaceChildren(image,...(hit?[hit]:[]));
      canvas.replaceChildren(display);resize();
      note.textContent="Física "+current.physical+(current.printed?" · Impresa "+current.printed:"")+
        (current.path?" · "+current.path:"")+(current.digest?" · "+short(current.digest):"");
    } catch(error) {
      if(ticket===serial){canvas.replaceChildren(empty(error.message));note.textContent="Ejemplar no disponible";}
    }
  }
  const width=input("split",pref("split",108),{type:"range",min:65,max:155,step:2,"aria-label":"Anchura del panel documental"});
  width.addEventListener("input",()=>{
    const grid=canvas.closest(".review");
    if(grid)grid.style.setProperty("--viewer",(width.value/100)+"fr");
    remember("split",width.value);
  });
  page.addEventListener("change",()=>show({physical:page.value,printed:null,bbox:null,path:null}));
  zoom.addEventListener("input",resize);
  zoom.addEventListener("change",()=>show());
  const element=panel("Documento original",book(record.source_id),
    [h("div",{class:"viewer-tools"},fieldLabel("Página física",page),
      fieldLabel("Zoom",h("span",{class:"inline"},zoom,zoomText)),fieldLabel("Anchura",width)),canvas,note],null,"viewer");
  return {element,show};
}

function showQuality(row) {
  return h("div",{},h("div",{class:"state-line"},status(row.incorporation),status(row.contrast),
    row.authority && chip("Auditoría · "+short(row.authority))),
    h("dl",{class:"field-list"},[
      ["Extracción",row.documentary_extraction],["Completitud",row.completeness],["Identidad",row.identity],
      ["Automatización",row.automation],
    ].map(([title,value])=>h("div",{class:"field"},h("dt",{},title),h("dd",{},label(value))))),
    row.reasons?.length && h("ul",{class:"tree"},row.reasons.map(reason=>h("li",{},label(reason)))),
    row.dependencies?.length && h("div",{class:"record-block"},h("h3",{},"Dependencias"),
      row.dependencies.map(d=>h("p",{class:"meta"},label(d.role)," · ",d.name||d.version_id||"Sin destino"," · ",label(d.state)))));
}

function fieldsPanel(record,doc) {
  const inspection=h("div",{class:"record-block"});
  const information=new Map(record.paths.map(path=>[path.path,path]));
  const fieldList=Object.entries(record.fields).map(([key,val])=>{
    const path=information.get(key);
    return h("div",{class:"field"},h("dt",{},path?act(key,async()=>{
      const sources=await request("/api/evidence",{revision:ui.revision,id:record.id,field:key});
      if(!sources.length){inspection.replaceChildren(notice("Sin localizadores para este campo."));return;}
      const rowSelector=select("locator",sources.map((r,i)=>[i,book(r.source_id)+" · p. "+r.physical+" · "+label(r.state)]),"0");
      const result=h("div");
      function choose() {
        const value=sources[Number(rowSelector.value)];
        doc.show(value);
        result.replaceChildren(h("dl",{class:"field-list"},
          [["Texto original",value.raw],["Texto reconstruido",value.reconstructed],["Valor extraído",value.field_value],
           ["Método y confianza",label(value.method)+" · "+label(value.confidence)]].map(([k,v])=>
             h("div",{class:"field"},h("dt",{},k),h("dd",{},valueTree(v))))));
      }
      rowSelector.addEventListener("change",choose);
      inspection.replaceChildren(h("h3",{},"Evidencia · "+key),fieldLabel("Localizador",rowSelector),result,
        ...(sources.length>1 ? [h("details",{},h("summary",{},"Comparar "+sources.length+" localizadores"),
          table(["Página","Estado","Texto original","Valor leído"],sources.map(r=>[
            act(book(r.source_id)+" "+r.physical,()=>doc.show(r),"text-button"),
            status(r.state),valueTree(r.raw),valueTree(r.value)])))] : []));
      choose();
    },"text-button"):key,path && h("p",{class:"meta"},path.locators+" · "+path.states.split(",").map(label).join(" / "))),
    h("dd",{},valueTree(val)));
  });
  const cellRows=record.cells.map(c=>[c.row_no+1,c.column_no+1,valueTree(c.raw),valueTree(c.value),status(c.status),
    act("Ver",()=>doc.show(c),"text-button")]);
  return h("div",{},inspection,h("dl",{class:"field-list"},fieldList),
    cellRows.length?h("details",{},h("summary",{},"Celdas de la tabla · "+cellRows.length),
      table(["Fila","Col.","Original","Valor","Estado","Página"],cellRows)):null);
}

function decisionLog(decisions, area, subject) {
  const entries=decisions.filter(x=>x.area===area&&x.subject===subject);
  return entries.length ? h("details",{},h("summary",{},"Decisiones registradas · "+entries.length),
    entries.map(row=>h("div",{class:"record-block"},h("strong",{},ui.info[area+"_actions"][row.action]||row.action),
      h("p",{class:"meta"},day(row.created)+" · "+short(row.revision)),h("p",{},row.reason),
      row.data.value!==null && valueTree(row.data.value)))) : null;
}

function issuePanel(record,doc,selected,reload) {
  if(!record.issues.length)return empty("Este expediente no tiene incidencias registradas.");
  return h("div",{},record.issues.map(issue=>{
    const previous=record.decisions.find(event=>event.area==="issue"&&event.subject===issue.id);
    const form=h("form",{class:"form-grid"});
    const action=select("action",Object.entries(ui.info.issue_actions),"pending");
    const type=issue.field.startsWith("abilities.")?"ability":typeof issue.observed==="number"?"number":"text";
    const proposed=editorControl(issue.field,type,previous?.data.value??null,()=>[]);
    const justification=reasonInput(), reference=input("reference",undefined,{placeholder:"Ejemplar, página o referencia editorial"});
    const proposedField=fieldLabel("Valor propuesto",proposed.element);
    proposedField.hidden=true;
    action.addEventListener("change",()=>proposedField.hidden=action.value!=="propose");
    form.append(fieldLabel("Decisión",action),fieldLabel("Referencia",reference),proposedField,
      fieldLabel("Justificación",justification,true),h("div",{class:"actions span"},
        h("button",{type:"submit",class:"primary"},"Registrar decisión")));
    form.addEventListener("submit",async event=>{
      event.preventDefault();
      try {
        await request("/api/decide",{},{
          area:"issue",revision:ui.revision,candidate:record.id,issue:issue.id,previous:previous?.id??null,
          action:action.value,field:issue.field,value:proposed.get(),reason:justification.value,reference:reference.value,
        });
        notify("Decisión registrada en el historial local.");
        await reload("incidencias",issue.id);
      } catch(error){notify(error.message,true);}
    });
    const seen=act("Ver evidencia",async()=>{
      const field=issue.code==="prose_geometry_conflict"?issue.code:issue.field;
      const list=await request("/api/evidence",{revision:ui.revision,id:record.id,field});
      await doc.show(list[0]||issue);
    },"","external");
    return h("details",{class:"record-block",open:selected===issue.id},
      h("summary",{},status(issue.severity)," ",issue.field," · ",issue.code),
      h("p",{class:"meta"},issue.explanation),h("p",{},"Lectura original · ",valueTree(issue.original)),
      h("p",{},"Extraído · ",valueTree(issue.observed)),
      previous&&h("p",{class:"meta"},"Última decisión local · ",ui.info.issue_actions[previous.action]),
      previous?.data?.value!=null && h("p",{},"Última propuesta · ",valueTree(previous.data.value)),
      h("div",{class:"actions"},seen),form,decisionLog(record.decisions,"issue",issue.id));
  }));
}

function picker(labelText, onSelect, {candidate=false, category="", initial=null, canonicalOnly=false}={}) {
  const search=input("lookup",initial?.name||"",{type:"search",autocomplete:"off",placeholder:"Escribe parte del nombre"});
  const output=h("div",{class:"picker-results",role:"group","aria-label":"Coincidencias"});
  const chosen=h("p",{class:"meta"},initial?.name||"Selecciona una coincidencia.");
  let serial=0,timer;
  search.addEventListener("input",()=>{
    clearTimeout(timer);
    const ticket=++serial;
    onSelect(null);
    chosen.textContent="Selecciona una coincidencia.";
    timer=setTimeout(async()=>{
      const q=search.value.trim();
      if(q.length<2){output.replaceChildren();return;}
      try {
        const area=candidate?"documentary":"canonical";
        const jobs=[request("/api/catalog",{revision:ui.revision,area,q,category,limit:8})];
        if(!candidate&&!canonicalOnly)jobs.push(request("/api/drafts",{q,category,state:"draft",limit:6}));
        const [catalogRows,local]=await Promise.all(jobs);
        if(ticket!==serial)return;
        const rows=[
          ...catalogRows.rows.map(r=>({name:r.name,id:candidate?"candidate:"+ui.revision+"/"+r.id:"canonical:"+r.id,
            category:r.category,details:r.name_en||r.source_id||"Canónica",raw:r})),
          ...(local?.rows||[]).map(r=>({name:r.name,id:"draft:"+r.id,category:r.category,details:"Borrador",raw:r})),
        ];
        output.replaceChildren(...(rows.length?rows.map(r=>act(
          h("span",{},r.name,h("small",{class:"meta"}," · "+cat(r.category)+" · "+r.details)),()=>{
            search.value=r.name;chosen.textContent=r.name;output.replaceChildren();onSelect(r);
          },"text-button")):[h("p",{class:"meta"},"Sin coincidencias.")]));
      } catch(error){output.replaceChildren(h("p",{class:"meta critical"},error.message));}
    },180);
  });
  return h("div",{class:"picker"},fieldLabel(labelText,search),chosen,output);
}

function displayPicker(labelText,onSelect,settings={}) {
  const element=picker(labelText,onSelect,settings);
  return element;
}

async function compareIdentity(target,record,into) {
  if(!target){into.replaceChildren();return;}
  const entity=await request("/api/entity",{id:target.id.replace("canonical:","")});
  const displayed=entity.seed || entity.record?.payload || {};
  const payload=displayed.fields || displayed;
  const keys=new Set([...Object.keys(record.fields).slice(0,55),...Object.keys(payload).slice(0,55)]);
  into.replaceChildren(h("div",{class:"state-line"},link("identidad",entity.name_es||entity.id,{id:entity.id},"row-link"),
    entity.name_en&&chip(entity.name_en),chip(cat(entity.category))),h("p",{class:"meta"},
    (entity.versions?.filter(v=>v.active).length||0)+" versiones activas"),
    h("details",{},h("summary",{},"Comparar campos"),table(["Campo","Candidato","Versión canónica"],
      [...keys].map(key=>[key,valueTree(record.fields[key]),valueTree(payload[key])]))));
}

function reconcile(record,reload) {
  const previous=record.decisions.find(event=>event.area==="identity");
  const suggested=record.canonical_id||record.provenance.hypotheses?.[0];
  let selected=suggested?{id:"canonical:"+suggested,name:suggested}:null;
  const comparison=h("div",{class:"record-block"});
  const form=h("form",{class:"form-grid"});
  const action=select("action",Object.entries(ui.info.identity_actions),"pending");
  const justification=reasonInput(),reference=input("reference",undefined,{placeholder:"Fuente, revisión y campo"});
  form.append(fieldLabel("Decisión",action),fieldLabel("Referencia",reference),
    h("div",{class:"span"},displayPicker("Buscar identidad canónica",value=>{
      selected=value;
      compareIdentity(value,record,comparison).catch(error=>notify(error.message,true));
    },{initial:selected,canonicalOnly:true})),
    fieldLabel("Justificación",justification,true),h("div",{class:"actions span"},
      h("button",{type:"submit",class:"primary"},"Guardar correspondencia")));
  form.addEventListener("submit",async event=>{
    event.preventDefault();
    try {
      await request("/api/decide",{},{
        area:"identity",revision:ui.revision,candidate:record.id,previous:previous?.id??null,
        action:action.value,target:selected?.id,reason:justification.value,reference:reference.value,
      });
      notify("Correspondencia registrada como decisión local.");
      await reload("identidad");
    }catch(error){notify(error.message,true);}
  });
  const hypotheses=[...new Set([record.canonical_id,...(record.provenance.hypotheses||[])].filter(Boolean))];
  if(selected)compareIdentity(selected,record,comparison).catch(error=>notify(error.message,true));
  return h("div",{},h("h3",{},"Correspondencias del candidato"),
    h("p",{class:"meta"},cat(record.category)," · ",label(record.resolution)),
    h("div",{class:"actions"},hypotheses.map(id=>link("identidad",id,{id},"button"))),
    comparison,form,decisionLog(record.decisions,"identity",record.id));
}

async function candidatePage(container,params) {
  const record=await request("/api/candidate",{revision:ui.revision,id:params.get("id")});
  const doc=viewer(record);
  const body=h("div",{class:"panel-body",role:"tabpanel"});
  const candidateRef="candidate:"+ui.revision+"/"+record.id;
  function reload(tab,issue) {
    const newHref=href("expediente",{id:record.id,tab,issue});
    history.replaceState(null,"",newHref);
    return render();
  }
  const tabs=[["campos","Campos"],["incidencias","Incidencias"],["identidad","Identidad"],
    ["relaciones","Relaciones"],["historial","Historial"],["aptitud","Aptitud"]];
  function change(key) {
    if(key==="incidencias") {
      body.replaceChildren(issuePanel(record,doc,params.get("issue"),reload));
      const selected=record.issues.find(i=>i.id===params.get("issue"));
      if(selected)request("/api/evidence",{revision:ui.revision,id:record.id,
        field:selected.code==="prose_geometry_conflict"?selected.code:selected.field})
        .then(rows=>doc.show(rows[0]||selected)).catch(error=>notify(error.message,true));
    } else if(key==="identidad") body.replaceChildren(reconcile(record,reload));
    else if(key==="relaciones") relationships(body,candidateRef);
    else if(key==="historial") body.replaceChildren(table(["Revisión","Fecha","Estado","Identidad"],
      record.history.map(r=>[h("span",{class:"code"},short(r.id)),day(r.created),status(r.status),status(r.resolution)])),
      record.decisions.length?table(["Área","Decisión","Fecha","Motivo"],record.decisions.map(r=>
        [r.area==="issue"?"Incidencia":"Identidad",ui.info[r.area+"_actions"][r.action],day(r.created),r.reason])):null);
    else if(key==="aptitud") body.replaceChildren(showQuality(record.quality));
    else body.replaceChildren(fieldsPanel(record,doc));
  }
  const selected=params.get("tab")||"campos";
  const review=h("div",{class:"review viewer-resized"},doc.element,h("section",{class:"panel"},
    makeTabs(tabs,selected,change),body));
  review.style.setProperty("--viewer",(pref("split",108)/100)+"fr");
  container.replaceChildren(heading(record.name,book(record.source_id)+" · p. "+record.physical+
    " · "+cat(record.category)+" · "+label(record.status),
    [sheetLink(candidateRef,"Abrir ficha",{},"button primary"),
     link("cotejo","Cotejar incidencias",{id:record.id},"button")]),review);
  doc.show();
  change(selected);
}

async function identityPage(container,params) {
  const id=params.get("id");
  const record=await request("/api/entity",{id,version:params.get("version")});
  const reference="canonical:"+id;
  const body=h("div",{class:"panel-body",role:"tabpanel"});
  const tabs=[["perfil","Perfil"],["versiones","Versiones y fuentes"],["relaciones",
    ["spell","class","subclass"].includes(record.category)?"Acceso y requisitos":"Relaciones"]];
  const change=key=>{
    if(key==="versiones")body.replaceChildren(table(["Versión","Fuente","Tipo","Página","Estado"],
      record.versions.map(v=>[link("identidad",v.version_id,{id,version:v.version_id}),
        v.title,v.kind,v.page||"—",label(v.active?"Activa":"Histórica")])));
    else if(key==="relaciones")relationships(body,reference);
    else body.replaceChildren(h("div",{class:"state-line"},status(record.record?.review),status(record.record?.automation),
      chip("Versión "+(record.version||"—"))),h("dl",{class:"field-list"},
      Object.entries(record.record?.payload||{}).map(([field,value])=>
        h("div",{class:"field"},h("dt",{},field),h("dd",{},valueTree(value))))));
  };
  const initial=params.get("tab")||(params.has("version")?"perfil":"versiones");
  container.replaceChildren(heading(record.name_es||record.name_en||id,
    [record.name_en,cat(record.category),label(record.scope)].filter(Boolean).join(" · "),
    [link("editor",[icon("plus"),"Crear propuesta"],{source:reference,scope:"proposal"},"button primary"),
     link("editor","Crear variante",{source:reference,scope:"variant"},"button")]),
    h("section",{class:"panel"},makeTabs(tabs,initial,change),body));
  change(initial);
}

async function draftsPage(container,params) {
  const output=h("div"), form=h("form",{class:"filters"});
  const filters=pref("draft.filters",{});
  form.append(fieldLabel("Buscar",input("q",params.get("q")||filters.q||"",{type:"search",placeholder:"Título del borrador"})),
    fieldLabel("Tipo",select("scope",opt("Todos",{homebrew:"Homebrew",proposal:"Propuesta",variant:"Variante"}),filters.scope||"")),
    fieldLabel("Categoría",select("category",opt("Todas",ui.info.categories),filters.category||"")),
    fieldLabel("Disponibilidad",select("state",opt("Cualquier estado",
      {draft:"Borrador",hidden:"Oculto",archived:"Archivado",inactive:"Desactivado",discarded:"Descartado"}),filters.state||"")));
  let page=1,serial=0,timer;
  async function load() {
    const seq=++serial;
    const query=Object.fromEntries(new FormData(form));
    remember("draft.filters",query);
    try {
      const data=await request("/api/drafts",{...query,page});
      if(seq!==serial||!output.isConnected)return;
      const previous=act("Anterior",()=>{page--;load();});
      const next=act("Siguiente",()=>{page++;load();});
      previous.disabled=page<=1;next.disabled=page*data.limit>=data.total;
      output.replaceChildren(table(["Borrador","Categoría","Tipo","Estado","Versión","Último cambio"],
        data.rows.map(r=>[link("editor",r.name,{id:r.id},"row-link"),cat(r.category),label(r.scope),
          status(r.state),r.version,day(r.updated)])),h("div",{class:"pagination"},count(data.total)+" registros",
            h("div",{class:"inline"},previous,next)));
    }catch(error){output.replaceChildren(h("p",{class:"empty critical"},error.message));}
  }
  form.addEventListener("submit",event=>{event.preventDefault();page=1;load();});
  form.addEventListener("input",()=>{clearTimeout(timer);page=1;timer=setTimeout(load,160);});
  container.replaceChildren(heading("Borradores","Versiones privadas de propuestas, variantes y contenido propio.",
    [link("editor",[icon("plus"),"Nuevo borrador"],{},"button primary")]),h("section",{class:"panel"},form,output));
  load();
}

const fromLines = value => String(value||"").split("\n").map(line=>line.trim()).filter(Boolean);

function structured(value,name) {
  if(value===null||typeof value!=="object") {
    if(typeof value==="boolean") {
      const control=h("input",{type:"checkbox",checked:value,"aria-label":name});
      return {element:control,get:()=>control.checked};
    }
    const control=input("",value??"",{type:typeof value==="number"?"number":"text",step:"any","aria-label":name});
    return {element:control,get:()=>control.value===""?null:typeof value==="number"?Number(control.value):control.value};
  }
  const isArray=Array.isArray(value);
  const rows=Object.entries(value).map(([key,v])=>({key,...structured(v,name+" "+key)}));
  const list=h("div",{class:"stack"},rows.map(row=>fieldLabel(isArray?String(Number(row.key)+1):row.key,row.element)));
  return {element:h("details",{},h("summary",{},"Editar estructura"),list),
          get:()=>isArray?rows.map(r=>r.get()):Object.fromEntries(rows.map(r=>[r.key,r.get()]))};
}

function editorControl(key,type,value,columns) {
  if(type==="lines"){
    if(value && typeof value==="object" && (!Array.isArray(value)||value.some(v=>v&&typeof v==="object"))){
      return structured(value,key);
    }
    const textarea=h("textarea",{value:Array.isArray(value)?value.join("\n"):value||""});
    return {element:textarea,get:()=>fromLines(textarea.value)};
  }
  if(type==="ability" || type==="price" || type==="weight") {
    const keys=type==="ability"?["score","modifier"]:type==="price"?["amount","currency"]:["quantity","unit"];
    const controls=keys.map((k,i)=>input("",value?.[k]??"",{
      type:type==="ability"||type==="price"&&i===0?"number":"text","aria-label":k,
      placeholder:({score:"Puntuación",modifier:"Modificador",amount:"Importe",currency:"Moneda",quantity:"Cantidad",unit:"Unidad"})[k],
    }));
    return {element:h("div",{class:"form-grid"},controls),get:()=>controls.every(c=>c.value==="")?null:
      Object.fromEntries(keys.map((k,i)=>[k,controls[i].type==="number"&&controls[i].value!==""?
        Number(controls[i].value):controls[i].value||null]))};
  }
  if(type==="objects"){
    const rows=[],list=h("div",{class:"stack"});
    function add(row={}) {
      const name=input("",row.name||"",{"aria-label":"Nombre de acción",placeholder:"Nombre de acción"});
      const description=h("textarea",{value:row.text||"","aria-label":"Texto de acción"});
      const group=h("div",{class:"record-block"},name,description);
      const entry={group,get:()=>({...row,name:name.value.trim(),text:description.value.trim()})};
      group.append(act("Quitar acción",()=>{rows.splice(rows.indexOf(entry),1);group.remove();}));rows.push(entry);list.append(group);
    }
    if(Array.isArray(value))value.forEach(add);
    return {element:h("div",{},list,act("Añadir acción",()=>add(),"","plus")),get:()=>rows.map(r=>r.get()).filter(r=>r.name||r.text)};
  }
  if(type==="grid"){
    const rows=[],list=h("div",{class:"stack"});
    function add(row=[]) {
      const width=Math.max(1,columns().length,row.length);
      const controls=Array.from({length:width},(_,i)=>structured(row[i]??null,"Columna "+(i+1)));
      const group=h("div",{class:"form-grid"},controls.map(control=>control.element));
      const entry={group,get:()=>columns().map((_,i)=>controls[i]?.get()??null)};
      group.append(act("Quitar fila",()=>{rows.splice(rows.indexOf(entry),1);group.remove();}));rows.push(entry);list.append(group);
    }
    if(Array.isArray(value))value.forEach(add);
    return {element:h("div",{},list,act("Añadir fila",()=>add(),"","plus")),get:()=>rows.map(r=>r.get())};
  }
  if(type==="boolean") {
    const control=select("",[["","Sin dato"],["true","Sí"],["false","No"]],value==null?"":String(value));
    return {element:control,get:()=>control.value===""?null:control.value==="true"};
  }
  if(value!==undefined&&value!==null&&typeof value==="object")return structured(value,key);
  const control=input("",value??"",{type:type==="integer"||type==="number"?"number":"text",
    step:type==="integer"?"1":"any"});
  return {element:control,get:()=>control.value===""?null:control.type==="number"?Number(control.value):control.value};
}

function confirmChange(title,description,purge=false) {
  const dialog=$("confirm");
  setUiText($("confirm-title"),title);
  setUiText($("confirm-copy"),description);
  $("confirm-label").hidden=!purge;
  $("confirm-word").value="";
  $("confirm-ok").disabled=purge;
  $("confirm-word").oninput=()=>$("confirm-ok").disabled=$("confirm-word").value!=="ELIMINAR";
  dialog.returnValue="cancel";
  dialog.showModal();
  return new Promise(resolve=>dialog.addEventListener("close",()=>resolve(dialog.returnValue==="ok"),{once:true}));
}

function draftForm(record, category, onSave) {
  const initial=record?.data||{name_es:"",name_en:"",fields:{}};
  const form=h("form",{class:"form-grid"});
  const controls = new Map(), existing=initial.fields;
  const name=input("name_es",initial.name_es,{placeholder:"Nombre visible"});
  const alternate=input("name_en",initial.name_en,{placeholder:"Nombre original o traducción"});
  const description=reasonInput(), custom=h("div",{class:"form-grid span"});
  const columns = ()=>controls.get("column_keys")?.get()||[];
  function add(key,title,type,value,full=false) {
    const widget=editorControl(key,type,value,columns);
    controls.set(key,widget);
    custom.append(fieldLabel(title,widget.element,full||["grid","objects","lines"].includes(type)));
  }
  const specialised=ui.info.forms[category]||[["paragraphs","Descripción","lines"]];
  for(const [key,title,type] of specialised)add(key,title,type,existing[key]);
  const otherFields=Object.keys(existing).filter(key=>!controls.has(key));
  const more=h("details",{class:"span"},h("summary",{},"Campos adicionales"),
    h("div",{class:"form-grid",id:"custom-form"}));
  const extra=more.lastChild;
  otherFields.forEach(key=>{
    const data=existing[key];
    const widget=editorControl(key,typeof data==="boolean"?"boolean":typeof data==="number"?"number":"text",data,columns);
    controls.set(key,widget);
    extra.append(fieldLabel(key,widget.element));
  });
  const newKey=input("", "",{placeholder:"Nombre del campo",maxlength:120});
  const newType=select("",[["text","Texto"],["number","Número"],["boolean","Sí / No"],["lines","Lista de líneas"]],"text");
  more.append(h("div",{class:"actions"},fieldLabel("Campo nuevo",newKey),fieldLabel("Tipo",newType),
    act("Añadir campo",()=>{
      const key=newKey.value.trim();
      if(!key||controls.has(key)){notify("Indica un nombre nuevo para el campo.",true);return;}
      const widget=editorControl(key,newType.value,null,columns);
      controls.set(key,widget);extra.append(fieldLabel(key,widget.element));newKey.value="";
      changed();widget.element.focus();
    },"","plus")));
  const indicator=h("span",{class:"meta",role:"status"},"Cambios guardados");
  function changed(){ui.dirty=true;indicator.textContent="Cambios sin guardar";}
  form.addEventListener("input",changed);
  form.addEventListener("click",event=>{
    if(event.target.closest("button")?.textContent?.match(/^(Añadir|Quitar) (acción|fila)/))changed();
  });
  form.append(fieldLabel("Nombre en español",name),fieldLabel("Nombre en inglés",alternate),custom,more,
    fieldLabel("Motivo de los cambios",description,true),
    h("div",{class:"actions span"},h("button",{type:"submit",class:"primary"},"Guardar borrador"),
      act("Cancelar cambios",async()=>{
        if(!ui.dirty||await confirmChange("Descartar cambios sin guardar","Se recuperará la última versión guardada.")){
          ui.dirty=false;await render();
        }
      }),indicator));
  form.addEventListener("submit",async event=>{
    event.preventDefault();
    const fields={...existing};
    for(const [key,control] of controls) {
      const value=control.get();
      if(value!==null && (!Array.isArray(value)||value.length) || Object.hasOwn(existing,key))fields[key]=value;
    }
    const submit=form.querySelector("[type=submit]");
    submit.disabled=true;
    try {
      await onSave({name_es:name.value,name_en:alternate.value,fields},description.value);
      ui.dirty=false;
    } catch(error){notify(error.message,true);}
    finally {submit.disabled=false;}
  });
  return form;
}

async function editorPage(container,params) {
  if(!params.has("id")) {
    const ref=params.get("source");
    if(ref) {
      const check=h("form",{class:"form-grid panel-body"});
      const reason=reasonInput();
      check.append(fieldLabel("Justificación",reason,true),h("div",{class:"actions span"},
        h("button",{type:"submit",class:"primary"},"Crear copia de trabajo"),link("borradores","Volver",{},"button")));
      check.addEventListener("submit",async event=>{
        event.preventDefault();
        try {
          const created=await request("/api/drafts",{},
            {scope:params.get("scope")||"proposal",source_ref:ref,reason:reason.value});
          location.hash=href("editor",{id:created.id});
        }catch(error){notify(error.message,true);}
      });
      container.replaceChildren(heading(params.get("scope")==="variant"?"Crear variante":"Crear propuesta",
        "Se abre una copia privada ligada a la fuente."),panel("Origen",null,h("div",{},
          h("p",{class:"panel-body code"},ref),check)));
      return;
    }
    const category=select("category",Object.entries(ui.info.categories),"spell");
    const into=h("div",{class:"panel-body"});
    const mount=()=>into.replaceChildren(draftForm(null,category.value,async(data,reason)=>{
      const created=await request("/api/drafts",{},{scope:"homebrew",category:category.value,data,reason});
      ui.dirty=false;notify("Borrador homebrew creado.");
      location.hash=href("editor",{id:created.id});
    }));
    let selected=category.value;
    category.addEventListener("change",async()=>{
      if(ui.dirty && !await confirmChange("Cambiar de categoría","Se descartarán los campos del formulario actual.")){
        category.value=selected;return;
      }
      ui.dirty=false;selected=category.value;mount();
    });
    container.replaceChildren(heading("Nuevo borrador","Define una ficha homebrew local."),
      panel("Contenido",null,[h("div",{class:"panel-body"},fieldLabel("Categoría",category)),into]));
    mount();
    return;
  }
  const draft=await request("/api/draft",{id:params.get("id")});
  const body=h("div",{class:"panel-body",role:"tabpanel"});
  let selected=params.get("tab")||"editar";
  const reference="draft:"+draft.id;
  async function changeDraft(action,details={}) {
    const result=await request("/api/draft",{},{id:draft.id,version:draft.version,action,...details});
    ui.dirty=false;
    if(result.purged) location.hash=href("borradores");
    else if(result.id!==draft.id)location.hash=href("editor",{id:result.id});
    else{
      history.replaceState(null,"",href("editor",{id:result.id,tab:selected}));
      await render();
    }
    notify(action==="edit"?"Borrador guardado.":"Cambio de borrador registrado.");
  }
  function historyPanel(){
    return h("div",{},draft.history.map(version=>h("details",{class:"record-block",open:version.version===draft.version},
      h("summary",{},"Versión "+version.version+" · "+label(version.state)),
      h("p",{class:"meta"},day(version.created)),h("p",{},version.reason),
      table(["Campo","Anterior","Guardado"],Object.entries(version.changes).map(([field,value])=>
        [field,valueTree(value.before),valueTree(value.after)])),
      act("Restaurar esta versión",async()=>{
        if(await confirmChange("Restaurar la versión "+version.version,"La restauración se guardará como una versión nueva.")){
          await changeDraft("restore",{restore_version:version.version,reason:"Restauración de la versión "+version.version});
        }
      }))));
  }
  function manage(){
    const duplicate=input("duplicate","Copia de "+draft.data.name_es);
    const reason=reasonInput();
    const dependencies=draft.dependencies.length ? table(["Origen","Destino","Relación"],draft.dependencies.map(d=>
      [d.name||d.source,d.target,(ui.info.links[d.kind]||[])[0]||d.kind])):notice("No hay relaciones activas ni borradores derivados.");
    const names={hide:"Ocultar",archive:"Archivar",deactivate:"Desactivar",discard:"Descartar",purge:"Eliminar definitivamente"};
    return h("div",{},h("h3",{},"Dependencias"),dependencies,
      h("div",{class:"form-grid"},fieldLabel("Motivo",reason,true),
        fieldLabel("Nombre de la copia",duplicate),h("div",{class:"actions"},act("Duplicar",()=>changeDraft("duplicate",{name:duplicate.value}))),
        h("div",{class:"actions span"},Object.entries(names).filter(([key])=>key!=="purge"||draft.state==="discarded")
          .map(([action,title])=>act(title,async()=>{
            if(!reason.value.trim()){notify("Indica el motivo.",true);reason.focus();return;}
            if (await confirmChange(title+" el borrador",action==="purge"?
              "Se eliminarán los datos y las versiones de este borrador propio. Studio comprueba si tiene referencias.":
              "La operación quedará registrada y podrá revisarse desde el historial.",action==="purge")){
              await changeDraft(action,{reason:reason.value,confirmation:action==="purge"?"ELIMINAR":null});
            }
          },action==="purge"||action==="discard"?"danger":"")))));
  }
  function view(key){
    selected=key;
    if(key==="historial")body.replaceChildren(historyPanel());
    else if(key==="relaciones")relationships(body,reference);
    else if(key==="gestionar")body.replaceChildren(manage());
    else if(["draft","hidden"].includes(draft.state))body.replaceChildren(draftForm(draft,draft.category,
      (data,reason)=>changeDraft("edit",{data,reason})));
    else body.replaceChildren(notice("Restaura una versión desde el historial para seguir editando."),
      valueTree(draft.data.fields));
  }
  container.replaceChildren(heading(draft.data.name_es,
    cat(draft.category)+" · "+label(draft.scope)+" · "+label(draft.state)+" · Versión "+draft.version,
    [link("borradores","Volver a borradores",{},"button")]),
    h("section",{class:"panel"},makeTabs([["editar","Editar"],["relaciones",
      ["spell","class","subclass"].includes(draft.category)?"Acceso y requisitos":"Relaciones"],
      ["historial","Historial"],["gestionar","Gestionar"]],selected,key=>{
        if(ui.dirty&&key!=="editar"){
          confirmChange("Salir del formulario","Se descartarán los cambios sin guardar.").then(ok=>{
            if(ok){ui.dirty=false;view(key);}
            else [...body.previousSibling.children].forEach((el,i)=>el.setAttribute("aria-selected",String(i===0)));
          });
        }else view(key);
      }),body));
  view(selected);
}

function refLink(ref,name) {
  if(ref.startsWith("canonical:"))return link("identidad",name,{id:ref.slice(10)},"row-link");
  if(ref.startsWith("draft:"))return link("editor",name,{id:ref.slice(6)},"row-link");
  const [revision,id]=ref.slice(10).split("/");
  return link("expediente",name,{id,revision},"row-link");
}

async function relationships(container, reference) {
  container.replaceChildren(empty("Cargando relaciones…"));
  try {
    const data=await request("/api/links",{ref:reference});
    const origin=data.origin;
    let target=null, editing=null, resourceRef=null;
    const kind=select("kind",opt("Selecciona un tipo",
      Object.fromEntries(Object.entries(ui.info.links)
      .filter(([,entry])=>entry[1].includes(origin.category)||!entry[2].length||entry[2].includes(origin.category))
      .map(([key,entry])=>[key,entry[0]]))),origin.category==="spell"?"spell_access":"");
    const direction=select("direction",[["out","Saliente"],["in","Entrante"]],origin.category==="spell"?"in":"out");
    const mode=select("mode",opt("Selecciona un modo",ui.info.access),"");
    const classLevel=input("class_level","",{type:"number",min:1,max:20});
    const spellLevel=input("spell_level","",{type:"number",min:0,max:9});
    const uses=input("uses","",{type:"number",min:1});
    const resourceCode=h("p",{class:"meta"});
    const resource=h("div",{class:"span"},displayPicker("Recurso independiente",entry=>{
      resourceRef=entry?.id||null;
      resourceCode.textContent=resourceRef||"";
    },{category:"resource"}),resourceCode);
    const restrictions=h("textarea",{name:"restrictions",placeholder:"Condiciones adicionales"});
    const evidence=input("reference","",{placeholder:"Ejemplar, página o evidencia local"});
    const reason=reasonInput();
    const settings=h("div",{class:"form-grid span"},
      fieldLabel("Modo de acceso",mode),fieldLabel("Nivel de clase",classLevel),fieldLabel("Nivel de conjuro",spellLevel),
      fieldLabel("Usos",uses),resource);
    const setVisibility=()=>{
      settings.hidden=kind.value!=="spell_access";
      resource.hidden=mode.value!=="resource";
    };
    kind.addEventListener("change",setVisibility);mode.addEventListener("change",setVisibility);setVisibility();
    const caption=h("h3",{},"Nueva relación");
    const form=h("form",{class:"form-grid"});
    form.append(fieldLabel("Tipo",kind),fieldLabel("Dirección",direction),
      h("div",{class:"span"},displayPicker("Registro vinculado",entry=>target=entry)),
      settings,fieldLabel("Restricciones",restrictions,true),fieldLabel("Fuente y evidencia",evidence,true),
      fieldLabel("Justificación",reason,true),h("div",{class:"actions span"},
        h("button",{type:"submit",class:"primary"},"Guardar relación"),
        act("Cancelar cambios",()=>relationships(container,reference))));
    function draftFields() {
      return {mode:mode.value,class_level:classLevel.value,spell_level:spellLevel.value,uses:uses.value,
        resource_ref:mode.value==="resource"?resourceRef:null,restrictions:restrictions.value,reference:evidence.value};
    }
    form.addEventListener("submit",async event=>{
      event.preventDefault();
      const other=editing?(editing.source===reference?editing.target:editing.source):target?.id;
      if(!other){notify("Selecciona el registro que se vincula.",true);return;}
      try {
        await request("/api/links",{},{
          id:editing?.id,version:editing?.version,kind:kind.value,source:direction.value==="out"?reference:other,
          target:direction.value==="out"?other:reference,data:draftFields(),reason:reason.value,
        });
        notify("Relación guardada en ambos expedientes.");
        await relationships(container,reference);
      }catch(error){notify(error.message,true);}
    });
    function edit(row){
      editing=row;caption.textContent="Editar requisitos de la relación";
      kind.value=row.kind;direction.value=row.source===reference?"out":"in";
      mode.value=row.data.mode||"";classLevel.value=row.data.class_level||"";
      spellLevel.value=row.data.spell_level??"";uses.value=row.data.uses||"";
      resourceRef=row.data.resource_ref||null;resourceCode.textContent=resourceRef||"";restrictions.value=row.data.restrictions||"";
      evidence.value=row.data.reference||"";setVisibility();
      kind.disabled=true;direction.disabled=true;caption.scrollIntoView({block:"nearest"});
    }
    async function archive(row){
      if(await confirmChange("Archivar relación","El vínculo se podrá restaurar desde su historial.")){
        await request("/api/links",{},{id:row.id,version:row.version,archive:true,reason:"Archivado desde Studio"});
        await relationships(container,reference);
      }
    }
    function labelOther(row) {return refLink(row.source===reference?row.target:row.source,row.other);}
    const draftRows=data.drafts.map(row=>[
      row.source===reference?"Saliente":"Entrante",labelOther(row),ui.info.links[row.kind]?.[0]||row.kind,
      h("div",{},ui.info.access[row.data.mode]||"—",
        row.data.class_level && h("p",{class:"meta"},"Nivel de clase "+row.data.class_level),
        row.data.spell_level!==undefined&&row.data.spell_level!==""&&h("p",{class:"meta"},"Nivel de conjuro "+row.data.spell_level),
        row.data.resource_ref&&refLink(row.data.resource_ref,"Consultar recurso"),
        row.data.restrictions&&h("p",{class:"meta"},row.data.restrictions)),
      h("div",{class:"inline"},act("Editar",()=>edit(row),"text-button"),
        row.active&&act("Archivar",()=>archive(row),"text-button"),
        h("details",{},h("summary",{},"Historial"),row.history.map(v=>h("div",{class:"record-block"},
          "Versión "+v.version+" · "+day(v.created),h("p",{class:"meta"},v.reason),
          act("Restaurar",async()=>{
            if(await confirmChange("Restaurar requisitos","Se guardará una nueva versión de la relación.")){
              await request("/api/links",{},{id:row.id,version:row.version,restore:v.version,reason:"Restauración de requisitos"});
              await relationships(container,reference);
            }
          },"text-button"))))),
    ]);
    const isSpell=["spell","class","subclass"].includes(origin.category);
    const canonicalPanel=h("div");
    const scope=h("input",{type:"checkbox",checked:isSpell});
    async function canonicalPage(page) {
      try {
        const answer=await request("/api/links",{ref:reference,page,access:scope.checked});
        const data=answer.canonical;
        if(!data)return;
        const prev=act("Anterior",()=>canonicalPage(page-1)),next=act("Siguiente",()=>canonicalPage(page+1));
        prev.disabled=page<=1;next.disabled=page*data.limit>=data.total;
        canonicalPanel.replaceChildren(
          table(["Dirección","Registro","Tipo","Ruta","Versión"],data.rows.map(r=>{
            const id=reference.slice(10),other=r.source===id?r.target:r.source;
            return [r.source===id?"Saliente":"Entrante",refLink("canonical:"+other,r.other),
              r.kind==="classes"&&r.source.startsWith("spell:")?"Lista histórica de clase":r.kind,r.field_path,r.version_id];
          })),h("div",{class:"pagination"},count(data.total)+" relaciones",h("div",{class:"inline"},prev,next)));
      }catch(error){canonicalPanel.replaceChildren(h("p",{class:"critical"},error.message));}
    }
    scope.addEventListener("change",()=>canonicalPage(1));
    const canon = data.canonical && h("details",{open:isSpell},
      h("summary",{},"Relaciones canónicas"),h("label",{class:"inline"},scope," Solo vínculos con conjuros"),canonicalPanel);
    container.replaceChildren(h("h3",{},isSpell?"Acceso y requisitos":"Relaciones entrantes y salientes"),
      table(["Dirección","Registro","Tipo","Requisitos","Acciones"],draftRows,"Relaciones en borrador"),
      canon,h("hr",{class:"separator-line"}),caption,form);
    if(canon)canonicalPage(1);
  }catch(error){container.replaceChildren(h("p",{class:"empty critical"},error.message));}
}

function relationsPage(container,params) {
  const body=h("div",{class:"panel-body"});
  container.replaceChildren(heading("Relaciones","Comprueba dependencias y edita vínculos tipados en el espacio de trabajo."),
    panel("Buscar un registro",null,h("div",{class:"panel-body records-split"},
      displayPicker("Identidad o borrador",selection=>{if(selection)relationships(body,selection.id);}),
      displayPicker("Candidato documental",selection=>{if(selection)relationships(body,selection.id);},{candidate:true}))),
    h("div",{class:"panel"},body));
  if(params.get("ref"))relationships(body,params.get("ref"));
  else body.replaceChildren(empty("Selecciona un registro para consultar sus relaciones."));
}

async function publicationPage(container) {
  const data=await request("/api/publication",{revision:ui.revision});
  const rows=data.eligible.map(row=>[link("expediente",row.name,{id:row.id,tab:"aptitud"},"row-link"),
    cat(row.category),label(row.completeness),status(row.contrast),status(row.identity),
    row.dependencies?.map(d=>label(d.role)+" · "+label(d.state)).join(", ")||"Sin dependencias",
    status(row.incorporation)]);
  const drafts=data.drafts.map(row=>[link("editor",row.name,{id:row.id},"row-link"),cat(row.category),
    label(row.scope),status(row.state),row.version,"Pendiente de validación documental"]);
  const inspection=h("div",{class:"record-block"});
  container.replaceChildren(heading("Preparación editorial","Revisa la aptitud de los expedientes y el estado de los borradores."),
    h("div",{class:"stack"},panel("Evaluación de la revisión",data.run_id?"Cotejo registrado en "+data.run_id:
      "Esta revisión carece de evidencia de aptitud en los informes locales.",
      table(["Perfil","Categoría","Completitud","Contraste","Identidad","Dependencias","Aptitud"],rows),
      data.run_id&&link("auditorias","Ver auditoría",{run:data.run_id},"button")),
      panel("Borradores abiertos","Las decisiones de Studio quedan disponibles para un futuro lote editorial.",
        table(["Borrador","Categoría","Tipo","Estado","Versión","Validación"],drafts)),
      panel("Consultar otro expediente","Completitud, evidencia revisada y motivos de exclusión",h("div",{class:"panel-body"},
        displayPicker("Candidato documental",async value=>{
          if(!value){inspection.replaceChildren();return;}
          try {
            const candidate=await request("/api/candidate",{revision:ui.revision,id:value.raw.id});
            inspection.replaceChildren(link("expediente",candidate.name,{id:candidate.id,tab:"aptitud"},"row-link"),
              showQuality(candidate.quality));
          }catch(error){notify(error.message,true);}
        },{candidate:true}),inspection))));
}

async function auditPage(container,params) {
  const list=h("div"), selected=h("div",{class:"stack"}), progress=h("div",{class:"panel-body",role:"status"});
  let timer;
  const listOutput=h("div",{class:"panel-body",role:"status"});
  function jobControls(){return h("div",{class:"inline"},
    act("Auditoría rápida",()=>start("quick"),"","audit"),act("Auditoría completa",()=>start("full"),"primary","audit"));}
  async function start(mode){
    const result=await request("/api/audit",{},{revision:ui.revision,mode});
    ui.activeJob=result.id;poll();
  }
  async function poll(){
    clearTimeout(timer);
    if(!ui.activeJob||!progress.isConnected)return;
    try {
      const job=await request("/api/job",{id:ui.activeJob});
      const state={running:"En ejecución",cancelling:"Cancelando",cancelled:"Cancelada",finished:"Terminada",failed:"Error"}[job.state];
      progress.replaceChildren(h("div",{class:"state-line"},h("strong",{},state),
        chip(count(job.count)+" controles completados"),job.last?.id&&chip(job.last.id),job.last?.description),
        job.state==="running"&&h("div",{class:"actions"},act("Cancelar auditoría",()=>request("/api/cancel",{},{id:job.id}),"danger")),
        job.error&&h("p",{class:"critical"},job.error));
      if(["running","cancelling"].includes(job.state))timer=setTimeout(poll,400);
      else {
        ui.activeJob=null;
        if(job.run_id)await load(job.run_id);
      }
    } catch(error){progress.replaceChildren(h("p",{class:"critical"},error.message));ui.activeJob=null;}
  }
  async function show(run,listItem,references=[]){
    const result=await request("/api/audit",{run});
    const choices=h("div",{class:"inline"});
    const findingsOnly=h("input",{type:"checkbox",checked:true});
    choices.append(h("label",{class:"inline"},findingsOnly," Solo fallidos, avisos y revisión manual"));
    const matrix=h("div");
    function controls(){
      const rows=result.controls.filter(row=>!findingsOnly.checked||["FAIL","WARNING","MANUAL_REVIEW"].includes(row.status));
      matrix.replaceChildren(table(["Control","Estado","Resultado","Candidatos"],rows.map(row=>[
        h("div",{},h("strong",{},row.id),h("p",{class:"meta"},row.description)),
        status(row.status),row.explanation||"—",h("div",{class:"inline"},row.candidates.map(c=>
          link("expediente",c.name,{id:c.id,revision:listItem.revision},"row-link"))),
      ]),"Controles de auditoría"));
    }
    findingsOnly.addEventListener("change",controls);controls();
    const compareBox=h("div",{class:"panel-body"});
    const baseline=select("compare",[
      ["","Seleccionar una ejecución"],...references.filter(r=>r.run_id!==run).map(r=>
        [r.run_id,r.suite+" · "+short(r.revision)+" · "+day(r.created_utc)])],"");
    baseline.addEventListener("change",async()=>{
      if(!baseline.value){compareBox.replaceChildren();return;}
      try{
        const counterpart=references.find(r=>r.run_id===baseline.value);
        const other=await request("/api/audit",{run:baseline.value});
        const original=new Map(other.controls.map(row=>[row.id,row.status]));
        const deltas=result.controls.filter(row=>original.has(row.id)&&original.get(row.id)!==row.status)
          .map(row=>[row.id,row.description,status(original.get(row.id)),status(row.status)]);
        compareBox.replaceChildren(h("p",{class:"meta"},short(counterpart.revision)+" → "+short(listItem.revision)),
          table(["Resultado","Anterior","Seleccionada"],Object.keys(listItem.summary||{}).map(key=>[
            label(key),count(counterpart.summary?.[key]),count(listItem.summary?.[key])])),
          deltas.length?table(["Control","Descripción","Anterior","Seleccionada"],deltas):
            notice("Los controles compartidos mantienen el mismo estado."));
      }catch(error){compareBox.replaceChildren(h("p",{class:"critical"},error.message));}
    });
    selected.replaceChildren(panel(listItem.suite,day(listItem.created_utc),[h("div",{class:"panel-body"},choices),matrix],
      external(listItem.html,"Abrir informe HTML")),
      result.previous && panel("Comparación con la ejecución anterior",null,h("div",{class:"panel-body"},
        h("p",{},result.previous.run_id," · ",result.previous.dictamen),
        table(["Control","Anterior","Actual"],(result.previous.changes||[]).map(r=>[r.id,status(r.before),status(r.after)])))),
      panel("Comparar revisiones",null,[h("div",{class:"panel-body"},fieldLabel("Ejecución de referencia",baseline)),compareBox]));
  }
  async function load(preferred){
    const logs=await request("/api/audits",{});
    const current=logs.filter(l=>l.revision===ui.revision);
    const candidates=[...current,...logs.filter(l=>l.revision!==ui.revision)];
    if(!candidates.length){listOutput.replaceChildren(empty("Todavía no hay auditorías locales."));return;}
    const run=candidates.find(r=>r.run_id===preferred)||candidates[0];
    const choose=select("report",candidates.map(r=>[r.run_id,r.suite+" · "+day(r.created_utc)+" · "+short(r.revision)]),run.run_id);
    choose.addEventListener("change",()=>show(choose.value,candidates.find(r=>r.run_id===choose.value),candidates)
      .catch(error=>notify(error.message,true)));
    listOutput.replaceChildren(fieldLabel("Ejecución",choose));
    await show(run.run_id,run,candidates);
  }
  list.append(panel("Ejecuciones locales",null,listOutput),selected);
  container.replaceChildren(heading("Noctari Auditor","Ejecuta los controles en segundo plano y consulta sus resultados.",[jobControls()]),
    h("div",{class:"stack"},panel("Progreso de ejecución",null,progress),list));
  if(ui.activeJob)poll();else progress.textContent="No hay una auditoría en curso.";
  await load(params.get("run"));
}

function selectedArea(name) {
  return ({expediente:"catalogo",identidad:"catalogo",editor:"borradores",clases:"inicio"})[name]||name;
}

async function classPage(container) {
  const data=await request("/api/classes",{revision:ui.revision});
  const rows=data.classes.map(row=>[
    link("identidad",row.name_es,{id:row.id},"row-link"),row.extraction==="class"?"Perfil":row.extraction==="heading"?"Encabezado":"Sin ancla",
    row.anchors.map(a=>link("expediente",a.source_id.toUpperCase()+" "+a.physical,{id:a.id},"row-link")),
    count(row.subclasses.length),count(row.features.length),
    row.progressions.map(p=>link("expediente",p.source_id.toUpperCase()+" "+p.physical,{id:p.id},"row-link")),
    count(row.historical_levels),count(row.historical_links.spell||0),label(row.contrast),
  ]);
  container.replaceChildren(heading("Cobertura de clases","Candidatos de la revisión frente al catálogo histórico."),
    h("div",{class:"stack"},panel("Matriz de clases",data.notes,
      table(["Clase","Extracción","Ancla","Subclases","Rasgos","Progresión documental","Niveles históricos","Conjuros históricos","Contraste"],rows)),
      panel("Escuelas del mago por revisar","Anclas clasificadas como rasgos en la revisión",
        table(["Registro","Manual y página"],data.wizard_schools.map(row=>[
          link("expediente",row.name,{id:row.id},"row-link"),book(row.source_id)+" · "+row.physical]))),
      panel("Inventarios de conjuros","Entradas de lista registradas, sujetas a contraste",
        table(["Manual","Capítulo","Método","Entradas"],data.reference_lists.map(r=>[
          book(r.source_id),r.chapter,r.method,count(r.entries)]))),
      notice("La cobertura de recursos, opciones, prerrequisitos y reglas opcionales queda pendiente de cotejo por clase.")));
}

async function render() {
  const serial=++ui.generation;
  const content=$("content");
  const [raw,query=""]=location.hash.slice(1).split("?");
  const page=raw||"inicio", params=new URLSearchParams(query);
  ui.route=location.hash||"#inicio";
  if(params.get("revision")&&ui.info.revisions.some(r=>r.id===params.get("revision"))){
    ui.revision=params.get("revision");$("revision").value=ui.revision;remember("revision",ui.revision);
  }
  setUiText($("crumb"),page==="fichas" && params.get("category") ? cat(params.get("category")) : sectionName(page));
  document.title=tr(sectionName(page))+" · Compendium Studio";
  for(const node of $("nav").querySelectorAll("a")){
    const selected = node.dataset.page===selectedArea(page) && (node.dataset.category||"")===(params.get("category")||"")
      && (node.dataset.view||"")===(params.get("view")||(params.get("area")==="canonical"?"canonical":""));
    if(selected)node.setAttribute("aria-current","page");
    else node.removeAttribute("aria-current");
  }
  if(matchMedia("(max-width:690px)").matches){
    $("sidebar").classList.remove("is-open");
    $("menu-button").setAttribute("aria-expanded","false");
  }
  if(ui.renderUrl){URL.revokeObjectURL(ui.renderUrl);ui.renderUrl=null;}
  content.setAttribute("aria-busy","true");
  content.replaceChildren(empty("Cargando…"));
  const fragment=h("div");
  content.replaceChildren(fragment);
  const routes={inicio:dashboard,catalogo:catalogue,incidencias:(c,p)=>catalogue(c,p,true),expediente:candidatePage,
    identidad:identityPage,borradores:draftsPage,editor:editorPage,relaciones:relationsPage,
    auditorias:auditPage,publicacion:publicationPage,clases:classPage,...editorRoutes};
  try {
    await (routes[page]||dashboard)(fragment,params);
  }catch(error){
    if(serial===ui.generation)fragment.replaceChildren(heading("No se pudo abrir la vista",error.message,
      [act("Reintentar",render,"primary"),link("inicio","Ir al panel",{},"button")]));
  }finally{if(serial===ui.generation)content.setAttribute("aria-busy","false");}
}

async function start() {
  try {
    ui.info=await request("/api/info");
    const prior=pref("revision",null);
    ui.revision=ui.info.revisions.some(r=>r.id===prior)?prior:ui.info.revision;
    buildStudioNav($("nav"));
    $("search-icon").append(icon("search"));
    $("menu-button").append(icon("menu"));
    const narrow=matchMedia("(max-width:690px)");
    const shell=document.querySelector(".shell");
    function navigationState(){
      const folded=pref("navigation-collapsed",false);
      shell.classList.toggle("navigation-collapsed",folded);
      $("menu-button").setAttribute("aria-expanded",String(!narrow.matches&&!folded));
    }
    navigationState();
    narrow.addEventListener("change",navigationState);
    $("menu-button").addEventListener("click",()=>{
      const opened=narrow.matches?$("sidebar").classList.toggle("is-open"):shell.classList.toggle("navigation-collapsed")===false;
      if(!narrow.matches)remember("navigation-collapsed",!opened);
      $("menu-button").setAttribute("aria-expanded",String(opened));
    });
    const revision=$("revision");
    revision.replaceChildren(...ui.info.revisions.map(r=>h("option",{value:r.id},
      (r.phase||"01C2A")+" · "+short(r.id))));
    revision.value=ui.revision;
    revision.addEventListener("change",async()=>{
      if(ui.dirty&&!await confirmChange("Cambiar de revisión","Se descartarán los cambios sin guardar.")){
        revision.value=ui.revision;return;
      }
      ui.dirty=false;ui.revision=revision.value;remember("revision",ui.revision);
      history.replaceState(null,"","#inicio");render();
    });
    function search(){
      ui.focusSearch=true;
      if(location.hash.startsWith("#fichas")) {
        const field=$("content").querySelector("input[name=q]");
        if(field){field.focus();field.select();ui.focusSearch=false;return;}
      }
      location.hash=href("fichas");
    }
    $("quick-search").addEventListener("click",search);
    document.addEventListener("keydown",event=>{
      if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="k"){event.preventDefault();search();}
      if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==="s"&&["#editor","#ficha"].some(route=>ui.route?.startsWith(route))){
        event.preventDefault();$("content").querySelector("form")?.requestSubmit();
      }
    });
    window.addEventListener("beforeunload",event=>{if(ui.dirty){event.preventDefault();event.returnValue="";}});
    window.addEventListener("hashchange",async()=>{
      if(ui.dirty&&!await confirmChange("Salir del borrador","Se descartarán los cambios sin guardar.")){
        history.replaceState(null,"",ui.route);return;
      }
      if(ui.route?.startsWith("#ficha?")&&document.querySelector(".reading-workbench"))
        readingScroll.set(ui.route,window.scrollY);
      ui.dirty=false;render();
    });
    await render();
  }catch(error){
    $("content").replaceChildren(heading("No se pudo iniciar Studio",error.message,[act("Reintentar",start,"primary")]));
  }
}
