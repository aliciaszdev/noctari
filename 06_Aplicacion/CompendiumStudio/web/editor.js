"use strict";

const studioGroups = [
  ["Panel general","home",[["inicio","Resumen"],["borradores","Mis borradores"],["incidencias","Trabajo pendiente"]]],
  ["Personajes","layers",["class","subclass","race","subrace","background","feat","class_feature","racial_trait","progression"]],
  ["Magia","book",["spell","magic_item","summon"]],
  ["Bestiario","book",["creature","npc","lair","variant"]],
  ["Equipamiento","book",["weapon","armor","shield","equipment","tool","vehicle","poison"]],
  ["Reglamento","book",["rule","mechanic","proficiency","ability","skill","damage_type","condition","language",
    "size","creature_type","alignment","magic_school","weapon_property","resource","unit","table","trap","hazard"]],
  ["Personalización","edit",[["fichas","Homebrew",null,"drafts"],["traducciones","Traducciones"],["glosario","Glosario"]]],
  ["Administración avanzada","audit",[["catalogo","Catálogo documental"],["catalogo","Identidades canónicas",null,"canonical"],
    ["incidencias","Incidencias"],["relaciones","Relaciones"],["normalizaciones","Normalización"],["clases","Cobertura de clases"],
    ["auditorias","Auditorías"],["publicacion","Preparación editorial"],["ayuda","Primeros pasos"]]],
];
const entityNames = {
  weapon:"Nueva arma",armor:"Nueva armadura",shield:"Nuevo escudo",creature:"Nueva criatura",spell:"Nuevo conjuro",
  class:"Nueva clase",subclass:"Nueva subclase",race:"Nueva raza",subrace:"Nueva subraza",feat:"Nueva dote",
  table:"Nueva tabla",rule:"Nueva regla",magic_item:"Nuevo objeto mágico",background:"Nuevo trasfondo",npc:"Nuevo PNJ",
};
const smaller = (value) => h("small",{class:"meta alternative-name"},value);
const vocab = name => ui.info.editor.vocabulary[name];
const ruleChoices = name => ui.info.editor.library[name]||{};
function damageSummary(items=[]) {
  const damage=items.filter(effect=>effect.kind==="damage"&&effect.terms?.length);
  const plain=effect=>[termsText(effect.terms),vocab("damage")[effect.damage_type]?.toLowerCase()].filter(Boolean).join(" ");
  const cumulative=damage.filter(effect=>["base","extra"].includes(effect.mode)).map(plain).join(" + ");
  const contextual=damage.filter(effect=>!["base","extra"].includes(effect.mode)).map(effect=>{
    const qualifier=vocab("modes")[effect.mode];
    return plain(effect)+" ("+qualifier.toLowerCase()+(effect.group?": "+effect.group:"")+")";
  });
  return [cumulative,...contextual].filter(Boolean).join(" · ");
}

function buildStudioNav(container) {
  const choices = pref("navigation-groups",{});
  container.replaceChildren(...studioGroups.map(([title,glyph,entries],index)=>{
    const nodes = entries.map(item=>{
      const [page,name,category,view] = typeof item==="string" ? ["fichas",cat(item),item] : item;
      return h("a",{href:href(page,{category,view}),class:"nav-item","data-page":page,"data-category":category,
        "data-view":view},name);
    });
    const group=h("details",{class:"nav-group",open:choices[title]??(index===0||index===4)},
      h("summary",{},icon(glyph),title),h("div",{class:"nav-links"},nodes));
    group.addEventListener("toggle",()=>{choices[title]=group.open;remember("navigation-groups",choices);});
    return group;
  }));
}

function sheetLink(reference,title,extra={},cls="") {
  return link("ficha",title,{ref:reference,...extra},cls);
}

function viewReference(row,view) {
  if(row.configuration)return row.id;
  return view==="documentary" ? "candidate:"+ui.revision+"/"+row.id :
    view==="drafts" ? "draft:"+row.id : "canonical:"+row.id;
}

function studioPager(data,change) {
  const last = Math.max(1,Math.ceil(data.total/data.limit));
  const text = data.total ?
    count((data.page-1)*data.limit+1)+"–"+count(Math.min(data.page*data.limit,data.total))+" de "+count(data.total) :
    "0 resultados";
  const prev = act("Anterior",()=>change(data.page-1));
  const next = act("Siguiente",()=>change(data.page+1));
  prev.disabled=data.page<=1;
  next.disabled=data.page>=last;
  return h("div",{class:"pagination"},h("span",{role:"status"},text),
    h("div",{class:"inline"},prev,next));
}

async function studioLibrary(container,params) {
  let category=params.get("category")||"";
  let view=params.get("view")||"canonical";
  let serial=0, timer;
  const output=h("div",{class:"panel"});
  const query=input("q",params.get("q")||"",{type:"search",placeholder:"Nombre en español o inglés"});
  const source=select("manual",opt("Todas las fuentes",ui.info.books),params.get("manual")||"");
  const sort=select("sort",[["name","Nombre A–Z"],["name_desc","Nombre Z–A"],["updated","Última modificación"]],"name");
  const perPage=select("limit",[[10,"10"],[25,"25"],[50,"50"],[100,"100"]],String(pref("library-page-size",25)));
  const level=select("level",[["","Todos"],...Array.from({length:10},(_,i)=>[String(i),i===0?"Trucos":String(i)])],"");
  const state=select("state",opt("Cualquier estado",{draft:"Borrador",hidden:"Oculto",archived:"Archivado",
    inactive:"Desactivado",discarded:"Descartado"}),"");
  const variants=select("variants",[["base","Entidades base"],["only","Configuraciones"],["both","Base y configuraciones"]],
    params.get("variants")||"base");
  const visibleFilters=h("div",{class:"library-filters"},fieldLabel("Buscar",query),
    ...(!category ? [fieldLabel("Categoría",select("category",opt("Todas",ui.info.categories),"",{onchange:event=>{
      category=event.target.value;drawTabs();refresh(1);
    }}))] : []),
    fieldLabel("Orden",sort),fieldLabel("Por página",perPage));
  const contextualFilters=h("div",{class:"library-filters library-context"});
  const modeNames={canonical:"Compendio",drafts:"Borradores locales"};
  if(view==="documentary")modeNames.documentary="Expedientes documentales";
  const tabs=makeTabs(Object.entries(modeNames),view,key=>{view=key;drawTabs();refresh(1);});
  const tabsHost=h("div",{class:"library-tabs"},tabs);
  const descriptions={
    canonical:"Consulta el perfil unificado de cada identidad y sus fuentes.",
    documentary:"Fichas extraídas de los manuales. Su lectura y aptitud requieren cotejo.",
    drafts:"Cambios locales, variantes y fichas personales. Puedes retomarlos desde aquí.",
  };
  const context=h("p",{class:"meta library-context"});
  function drawTabs() {
    tabsHost.replaceChildren(makeTabs(Object.entries(modeNames),view,key=>{view=key;drawTabs();refresh(1);}));
    context.textContent=descriptions[view];
    contextualFilters.replaceChildren(...[
      view!=="drafts" && fieldLabel("Manual",source),
      ["canonical","documentary"].includes(view) && category==="spell" && fieldLabel("Nivel",level),
      view==="drafts" && fieldLabel("Estado",state),
      view==="drafts" && params.get("view")==="drafts" && h("span",{class:"meta"},"Solo contenido personal"),
      view==="canonical" && ["weapon","armor","shield"].includes(category) && fieldLabel("Mostrar",variants),
    ].filter(Boolean));
    sort.querySelector('[value="updated"]').disabled=view!=="drafts";
    sort.querySelector('[value="name_desc"]').disabled=view==="drafts";
    if(sort.selectedOptions[0]?.disabled)sort.value="name";
  }
  const dataLabels={
    weapon:["Daño","Propiedades","Precio","Peso"],armor:["CA base","Categoría","Precio","Peso"],
    shield:["Bonificador de CA","Precio","Peso"],spell:["Nivel","Escuela","Concentración","Ritual"],
    creature:["Desafío","CA","PG"],class:["Dado de golpe"],subclass:["Nivel de acceso"],
  };
  function summaryCells(row) {
    const p=row.profile||{};
    const details={
      weapon:[damageSummary(p.effects),p.properties?.map(k=>vocab("properties")[k]).join(", "),
        measureText(p.cost,vocab("currencies")),measureText(p.weight,vocab("units"))],
      armor:[p.base_ac,p.armor_category&&armorChoices[p.armor_category],measureText(p.cost,vocab("currencies")),measureText(p.weight,vocab("units"))],
      shield:[p.ac_bonus,measureText(p.cost,vocab("currencies")),measureText(p.weight,vocab("units"))],
      spell:[row.level===0?"Truco":row.level,vocab("schools")[p.school],triText(p.concentration),triText(p.ritual)],
      creature:[p.challenge,p.armor_class,p.hit_points],class:[p.hit_die?"d"+p.hit_die:null],subclass:[row.level],
    };
    return (details[category]||[]).map(value=>value===""||value===undefined ? null : value);
  }
  async function refresh(page=1) {
    const ticket=++serial;
    output.setAttribute("aria-busy","true");
    try {
      const filters={view,revision:ui.revision,category,q:query.value.trim(),sort:sort.value,limit:perPage.value,page};
      if(view==="drafts")Object.assign(filters,{state:state.value,scope:params.get("view")==="drafts"?"homebrew":""});
      else Object.assign(filters,{manual:source.value,level:category==="spell"?level.value:"",
        variants:["weapon","armor","shield"].includes(category)?variants.value:undefined});
      const data=await request("/api/studio/catalog",filters);
      if(ticket!==serial)return;
      const columns=["Nombre",...(!category?["Categoría"]:[]),...(dataLabels[category]||[]),"Procedencia","Estado",""];
      const rows=data.rows.map(row=>{
        const ref=viewReference(row,view);
        const name=sheetLink(ref,h("span",{},row.name,row.name_en&&row.name_en!==row.name?smaller(row.name_en):null),{},"row-link");
        return [name,...(!category?[cat(row.category)]:[]),...summaryCells(row),
          view==="drafts"?label(row.scope):row.source_id?book(row.source_id):"Compendio",
          view==="drafts"?(row.profile?.editorial==="approve"?chip("Aprobado localmente","good"):status(row.state)):
            view==="documentary"?status(row.status):row.configuration?chip("Configuración"):chip(readingStates[row.completion?.state]||"Identidad"),
          row.configuration?sheetLink(ref,"Comparar",{},"text-button"):sheetLink(ref,"Editar",{mode:"edit"},"text-button")];
      });
      output.replaceChildren(rows.length?table(columns,rows,category?cat(category):"Fichas"):
        empty("No hay fichas con esos filtros. Prueba otro nombre o cambia la procedencia."),
        studioPager(data,refresh));
    } catch(error) {
      if(ticket===serial)output.replaceChildren(notice(error.message));
    } finally { if(ticket===serial)output.setAttribute("aria-busy","false"); }
  }
  query.addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(()=>refresh(1),180);});
  for(const field of [source,sort,perPage,level,state,variants])field.addEventListener("change",()=>{
    remember("library-page-size",Number(perPage.value));refresh(1);
  });
  const title=category?cat(category):params.get("view")==="drafts"?"Homebrew":"Biblioteca";
  const create=category ? link("ficha",entityNames[category]||"Nueva ficha",{category,mode:"edit"},"primary button") :
    link("ficha","Nueva ficha",{mode:"edit"},"primary button");
  container.append(heading(title,null,[create]),tabsHost,context,
    h("div",{class:"library-controls"},visibleFilters,contextualFilters),output);
  drawTabs();
  await refresh();
  if(ui.focusSearch){query.focus();ui.focusSearch=false;}
}

const armorChoices={light:"Ligera",medium:"Media",heavy:"Pesada",custom:"Personalizada"};
const weaponChoices={simple:"Sencilla",martial:"Marcial",custom:"Personalizada"};
const weaponKinds={melee:"Cuerpo a cuerpo",ranged:"A distancia"};
const triText=value=>value===undefined||value===null?null:value?"Sí":"No";
const measureText=(value,units)=>value&&Number.isFinite(value.amount)&&units[value.unit]?
  fmt.format(value.amount)+" "+units[value.unit].toLowerCase():null;
const numberInput=(value,min,max,step=1)=>input("",value??"",{type:"number",min,max,step});
const readNumber=control=>control.value===""?undefined:Number(control.value);
const nonempty=object=>Object.fromEntries(Object.entries(object).filter(([,v])=>v!==undefined&&v!==""));
const freshId=()=>crypto.randomUUID();

function termsText(terms=[]) {
  return terms.map(term=>{
    if(term.kind==="dice")return (term.count||"?")+"d"+(term.sides||"?");
    if(term.kind==="ability")return vocab("abilities")[term.ability]||"característica";
    return String(term.value??"?");
  }).reduce((text,term)=>text ? text+(term.startsWith("-")?" − "+term.slice(1):" + "+term) : term,"");
}

function repeatEditor(title,initial,build,changed,{reorder=false,duplicate=false,addTitle="Añadir"}={}) {
  const list=h("div",{class:"repeat-list"});
  const entries=[];
  function add(data={},at=entries.length,focus=false) {
    const row=build(data);
    const buttons=h("div",{class:"repeat-actions"});
    const element=h("div",{class:"repeat-row"},row.element,buttons);
    const entry={row,element};
    function move(step) {
      const index=entries.indexOf(entry),to=index+step;
      if(to<0||to>=entries.length)return;
      const other=entries[to].element;
      if(step<0)other.before(element);
      else other.after(element);
      entries.splice(index,1);
      entries.splice(to,0,entry);
      changed();
    }
    if(reorder)buttons.append(act("Subir",()=>move(-1)),act("Bajar",()=>move(1)));
    if(duplicate)buttons.append(act("Duplicar",()=>{add({...row.get(),id:freshId()},entries.indexOf(entry)+1,true);changed();}));
    buttons.append(act("Quitar",()=>{
      const index=entries.indexOf(entry);
      entries.splice(index,1);
      element.remove();
      (entries[index]?.element||entries.at(-1)?.element||footer).querySelector("input,select,button")?.focus();
      changed();
    }));
    list.insertBefore(element,entries[at]?.element||null);
    entries.splice(at,0,entry);
    if(focus)element.querySelector("input,select,textarea")?.focus();
  }
  const footer=h("div",{class:"actions"},act(addTitle,()=>{add({},entries.length,true);changed();},"","plus"));
  initial.forEach(row=>add(row));
  const element=h("fieldset",{class:"editor-set"},h("legend",{},title),list,footer);
  return {element,get:()=>entries.map(entry=>entry.row.get())};
}

function formulaEditor(initial,changed) {
  return repeatEditor("Fórmula",initial,term=>{
    const kind=select("",[["dice","Dados"],["fixed","Modificador fijo"],["ability","Característica"]],term.kind||"dice");
    const countField=numberInput(term.count??1,1,1000);
    const sides=numberInput(term.sides??6,2,10000);
    const fixed=numberInput(term.value??0,-10000,10000);
    const ability=select("",Object.entries(vocab("abilities")),term.ability||"strength");
    const diceBox=h("div",{class:"form-grid"},fieldLabel("Cantidad",countField),fieldLabel("Caras",sides));
    const modifier=fieldLabel("Modificador",fixed);
    const characteristic=fieldLabel("Característica",ability);
    const redraw=()=>{diceBox.hidden=kind.value!=="dice";modifier.hidden=kind.value!=="fixed";characteristic.hidden=kind.value!=="ability";};
    kind.addEventListener("change",redraw);
    redraw();
    return {element:h("div",{class:"term-grid"},fieldLabel("Término",kind),diceBox,modifier,characteristic),get:()=>
      kind.value==="dice"?{kind:"dice",count:readNumber(countField),sides:readNumber(sides)}:
        kind.value==="fixed"?{kind:"fixed",value:readNumber(fixed)}:{kind:"ability",ability:ability.value}};
  },changed,{addTitle:"Añadir término"});
}

function effectsEditor(initial,changed,defaultKind) {
  return repeatEditor("Componentes de daño y efectos",initial,effect=>{
    const id=effect.id||freshId();
    const kind=select("",Object.entries(vocab("effects")),effect.kind||defaultKind);
    const mode=select("",Object.entries(vocab("modes")),effect.mode||"base");
    const type=select("",opt("Seleccionar tipo",vocab("damage")),effect.damage_type||"");
    const group=input("",effect.group||"",{placeholder:"Ej. Empuñadura"});
    const condition=input("",effect.condition||"");
    const target=input("",effect.target||"");
    const frequency=input("",effect.frequency||"");
    const resource=input("",effect.resource||"");
    const scaling=input("",effect.scaling||"");
    const origin=input("",effect.source||"");
    const critical=select("",opt("Sin especificar",{roll_dice_twice:"Doblar los dados",unchanged:"Sin cambio",
      documented:"Según la condición descrita"}),effect.critical||"");
    const preview=h("output",{class:"formula-preview","aria-live":"polite"});
    const typeField=fieldLabel("Tipo de daño",type);
    const groupField=fieldLabel("Grupo de alternativas o sustituciones",group);
    const formula=formulaEditor(effect.terms??[{kind:"dice",count:1,sides:6}],()=>{refresh();changed();});
    function refresh(){
      typeField.hidden=kind.value!=="damage";
      groupField.hidden=!["alternative","replacement"].includes(mode.value);
      preview.textContent=termsText(formula.get())+(kind.value==="damage"&&type.value?" "+vocab("damage")[type.value].toLowerCase():"");
    }
    const element=h("div",{class:"stack"},h("div",{class:"form-grid"},fieldLabel("Efecto",kind),fieldLabel("Aplicación",mode),
      typeField,groupField,fieldLabel("Condición o excepción",condition,true)),formula.element,preview,
      h("details",{},h("summary",{},"Objetivos, escalado y procedencia"),h("div",{class:"form-grid"},
        fieldLabel("Objetivo",target),fieldLabel("Frecuencia",frequency),fieldLabel("Recurso consumido",resource),
        fieldLabel("Escalado",scaling),fieldLabel("Críticos",critical),fieldLabel("Procedencia",origin))));
    element.addEventListener("input",refresh);
    refresh();
    return {element,get:()=>nonempty({id,kind:kind.value,mode:mode.value,damage_type:kind.value==="damage"?type.value:undefined,
      group:groupField.hidden?undefined:group.value,condition:condition.value,target:target.value,frequency:frequency.value,
      resource:resource.value,scaling:scaling.value,critical:critical.value,source:origin.value,terms:formula.get()})};
  },changed,{duplicate:true,reorder:true,addTitle:"Añadir componente"});
}

function progressionEditor(initial,changed) {
  const rows=[];
  const powers=["proficiency","uses","cantrips","spells","pact_slots"];
  for(let level=1;level<=20;level++){
    const saved=initial.find(row=>row.level===level)||{};
    const cells=powers.map((key,i)=>numberInput(saved[key]==="unlimited"?undefined:saved[key],0,i===0?30:100));
    const infinite=h("input",{type:"checkbox",checked:saved.uses==="unlimited","aria-label":"Usos ilimitados en nivel "+level});
    const traits=input("",saved.features||"",{"aria-label":"Rasgos del nivel "+level});
    const resources=input("",typeof saved.resources==="string"?saved.resources:"",{"aria-label":"Recursos del nivel "+level});
    const slots=Array.from({length:9},(_,i)=>numberInput(saved.slots?.find(s=>s.tier===i+1)?.count,0,100));
    cells.forEach((c,i)=>c.setAttribute("aria-label",["Competencia","Usos","Trucos","Conjuros","Espacios de pacto"][i]+" en nivel "+level));
    slots.forEach((c,i)=>c.setAttribute("aria-label","Espacios de grado "+(i+1)+" en nivel "+level));
    function redraw(){cells[1].disabled=infinite.checked;}
    infinite.addEventListener("change",()=>{redraw();changed();});
    redraw();
    rows.push({saved,cells:[level,cells[0],traits,resources,h("div",{class:"inline"},cells[1],h("label",{},infinite," Ilimitados")),
      cells[2],cells[3],cells[4],h("details",{},h("summary",{},"Grados 1–9"),
        h("div",{class:"slots-grid"},slots.map((control,i)=>fieldLabel(String(i+1),control))))],
    value:()=>({...nonempty({features:traits.value,resources:resources.value,
      ...Object.fromEntries(powers.map((key,i)=>[key,i===1&&infinite.checked?"unlimited":readNumber(cells[i])]))}),
      ...(slots.some(slot=>slot.value!=="")?{slots:slots.flatMap((slot,i)=>slot.value===""?[]:[{tier:i+1,count:Number(slot.value)}])}:{}),
    }),level});
  }
  return {element:h("section",{},h("h2",{},"Progresión de nivel"),notice("Deja en blanco los datos desconocidos. Marca «Ilimitados» cuando corresponda."),
    table(["Nivel","Competencia","Rasgos","Recursos","Usos","Trucos","Conjuros","Pacto","Espacios"],
      rows.map(row=>row.cells),"Progresión de niveles")),
    get:()=>rows.flatMap(row=>{
      const {level,features,resources,proficiency,uses,cantrips,spells,pact_slots,slots,...underlying}=row.saved;
      const values={...underlying,...row.value()};
      return Object.keys(values).length?[{level:row.level,...values}]:[];
    })};
}

function requirementEditor(initial,changed) {
  const kinds={class:"Clase",subclass:"Subclase",class_level:"Nivel de clase",total_level:"Nivel total",
    ability:"Característica mínima",race:"Raza",creature_type:"Tipo de criatura",proficiency:"Competencia",
    trait:"Rasgo",feat:"Dote",pact:"Pacto",resource:"Recurso",item:"Objeto",condition:"Estado",
    optional:"Regla opcional",documented:"Condición documentada"};
  const operators={all:"Todas (Y)",any:"Cualquiera (O)",exclude:"Excluir"};
  return repeatEditor("Requisitos y condiciones",initial,row=>{
    const kind=select("",Object.entries(kinds),row.kind||"documented");
    const operator=select("",Object.entries(operators),row.operator||"all");
    const group=input("",row.group||"",{placeholder:"Ej. Acceso inicial"});
    const value=input("",row.value||"");
    const ability=select("",opt("Seleccionar",vocab("abilities")),row.ability||"");
    const minimum=numberInput(row.minimum,1,30);
    const abilityField=fieldLabel("Característica",ability), minField=fieldLabel("Mínimo",minimum);
    const details=fieldLabel("Entidad o condición documentada",value,true);
    const lookup=h("div",{class:"span"});
    const taxonomy=select("",[["","Seleccionar"]],"");
    const taxonomyField=fieldLabel("Opción reglamentaria",taxonomy,true);
    const targets={class:"class",subclass:"subclass",race:"race",proficiency:"proficiency",trait:"class_feature",
      feat:"feat",resource:"resource",item:"equipment",optional:"rule"};
    let ref=row.ref;
    let selectedKind=row.kind;
    const redraw=()=>{abilityField.hidden=kind.value!=="ability";
      minField.hidden=!["ability","class_level","total_level"].includes(kind.value);
      const options=ruleChoices(kind.value);
      if(kind.value!==selectedKind){ref=undefined;selectedKind=kind.value;}
      lookup.replaceChildren();
      if(targets[kind.value])lookup.append(picker("Entidad requerida",entry=>{ref=entry?.id;changed();},
        {category:targets[kind.value],initial:row.ref&&ref?{name:row.label||"Entidad ya vinculada"}:null}));
      taxonomyField.hidden=!Object.keys(options).length;
      taxonomy.replaceChildren(...opt("Seleccionar",options).map(([id,title])=>h("option",{value:id},title)));
      taxonomy.value=ref||"";
      details.hidden=kind.value==="ability"||minField.hidden===false;};
    taxonomy.addEventListener("change",()=>{ref=taxonomy.value;changed();});
    kind.addEventListener("change",redraw);
    redraw();
    return {element:h("div",{class:"form-grid"},fieldLabel("Tipo de requisito",kind),fieldLabel("Combinación",operator),
      fieldLabel("Grupo",group),abilityField,minField,lookup,taxonomyField,details),get:()=>nonempty({kind:kind.value,operator:operator.value,
        group:group.value,ability:abilityField.hidden?undefined:ability.value,minimum:minField.hidden?undefined:readNumber(minimum),
        value:details.hidden?undefined:value.value,ref})};
  },changed,{addTitle:"Añadir requisito"});
}

function relationOptions(category) {
  const items=[];
  for(const [kind,[title,sources,targets]] of Object.entries(ui.info.links)){
    if(!["spell_access","equipment","subclass","proficiency","equipment_category","summon","base_item",
      "racial_trait","resource","action","lair","progression"].includes(kind))continue;
    if(sources.includes(category))items.push({kind,title,categories:targets,from_other:false});
    if(targets.includes(category))items.push({kind,title:kind==="spell_access"?"Clase, rasgo u opción con acceso al conjuro":title,
      categories:sources,from_other:true});
  }
  return items;
}

function relationEditor(category,reference,onQueue) {
  const choices=relationOptions(category);
  const section=h("section",{class:"stack"});
  if(!choices.length)return section;
  const chooser=select("",choices.map((o,i)=>[String(i),o.title]),"0");
  const setup=h("div",{class:"form-grid"});
  const queued=h("ul",{class:"queued-links"});
  const existing=h("div",{class:"stack"});
  const typeNames={individual:"Individual",category:"Por categoría",choice:"Elección",expertise:"Competencia doble"};
  function accessControls(data={}) {
    const mode=select("",Object.entries(ui.info.access),data.mode||"learn");
    const level=numberInput(data.class_level,1,20);
    const uses=numberInput(data.uses,1,1000);
    const referenceInput=input("",data.reference||"");
    const restriction=input("",data.conditions||data.restrictions||"");
    let resource=data.resource_ref;
    const resourcePicker=picker("Recurso independiente",row=>{resource=row?.id;},{category:"resource"});
    const redraw=()=>{resourcePicker.hidden=mode.value!=="resource"&&!resource;};
    mode.addEventListener("change",redraw);
    redraw();
    return {element:h("div",{class:"form-grid"},fieldLabel("Forma de acceso",mode),fieldLabel("Nivel de clase",level),
      fieldLabel("Usos",uses),fieldLabel("Procedencia",referenceInput),fieldLabel("Condiciones o restricciones",restriction,true),
      resourcePicker),get:()=>nonempty({...data,mode:mode.value,class_level:readNumber(level),uses:readNumber(uses),
        reference:referenceInput.value||"Definición privada de Studio",conditions:restriction.value,
        resource_ref:mode.value==="resource"?resource:undefined})};
  }
  async function load() {
    if(!reference)return;
    const data=await request("/api/links",{ref:reference});
    const rows=data.drafts.filter(row=>choices.some(c=>c.kind===row.kind));
    existing.replaceChildren(...[
      rows.length?h("h3",{},"Relaciones de trabajo"):null,
      ...rows.map(row=>{
        const other=row.source===reference?row.target:row.source;
        const settings=row.kind==="spell_access"&&row.active?accessControls(row.data):null;
        const save=async(change)=>{
          await request("/api/studio/relation",{},{
            ref:reference,id:row.id,version:row.version,...change,
          });
          notify("Relación actualizada.");
          await load();
        };
        return h("div",{class:"relation-row"},sheetLink(other,row.other),smaller(ui.info.links[row.kind][0]),
          row.kind==="spell_access"?chip(ui.info.access[row.data.mode]||"Acceso"):null,
          row.active?act("Archivar vínculo",async()=>{
            if(await confirmChange("Archivar vínculo","Dejará de estar activo en las dos fichas."))await save({archive:true});
          }):act("Restaurar vínculo",()=>save({restore:row.history.find(v=>v.active)?.version})),
          settings&&h("details",{},h("summary",{},"Editar acceso"),settings.element,
            act("Guardar acceso",()=>save({data:settings.get()}),"primary")));
      }),
      data.canonical?.rows.length?h("details",{},h("summary",{},"Relaciones del compendio ("+count(data.canonical.total)+")"),
        h("ul",{},data.canonical.rows.map(row=>h("li",{},sheetLink("canonical:"+
          (row.source===reference.slice(10)?row.target:row.source),row.other)))),
        link("relaciones","Ver todas",{ref:reference},"button")):null,
    ].filter(Boolean));
  }
  function draw() {
    const option=choices[Number(chooser.value)];
    const categories=option.categories;
    const group=select("",categories.map(key=>[key,cat(key)]),categories[0]||"");
    const pickerHost=h("div");
    const dataControl=option.kind==="spell_access"?accessControls():null;
    const proficiency=select("",Object.entries(typeNames),"individual");
    let target=null;
    function redrawPicker(){target=null;pickerHost.replaceChildren(picker("Busca la ficha",row=>{target=row;},{category:group.value}));}
    group.addEventListener("change",redrawPicker);
    redrawPicker();
    setup.replaceChildren(...[fieldLabel("Relación",chooser),fieldLabel("Categoría relacionada",group),
      h("div",{class:"span"},pickerHost),dataControl&&h("div",{class:"span"},dataControl.element),
      option.kind==="proficiency"&&fieldLabel("Tipo de competencia",proficiency),
      h("div",{class:"actions span"},act("Vincular ficha",()=>{
        if(!target)throw new Error("Selecciona la ficha que quieres vincular.");
        const operation={kind:option.kind,other:target.id,from_other:option.from_other,
          data:dataControl?.get()||(option.kind==="proficiency"?{mode:proficiency.value}:{})};
        const entry=h("li",{},target.name+" · "+option.title);
        const remove=onQueue(operation);
        entry.append(act("Quitar",()=>{remove();entry.remove();}));
        queued.append(entry);
        redrawPicker();
      }))].filter(Boolean));
  }
  chooser.addEventListener("change",draw);
  draw();
  load().catch(error=>existing.replaceChildren(notice(error.message)));
  section.append(existing,h("h3",{},"Vincular desde esta ficha"),setup,queued);
  return section;
}

function typedForm(initial,category,reference,onSave,onImpact=null) {
  const fields={...initial.fields};
  const data=structuredClone(fields.studio_profile||{});
  const queue=[];
  const form=h("form",{class:"workspace-form"});
  const messages=h("div",{class:"form-feedback",role:"alert"});
  const dirty=h("span",{class:"meta",role:"status"},"Cambios guardados");
  function changed(){ui.dirty=true;dirty.textContent="Cambios sin guardar";}
  form.addEventListener("input",changed);
  const nameEs=input("name_es",initial.name_es||"",{maxlength:250});
  const nameEn=input("name_en",initial.name_en||"",{maxlength:250});
  const tabs=new Map();
  const getters=[];
  function tab(key,title){
    const body=h("section",{class:"editor-tab",role:"tabpanel","aria-label":title});
    tabs.set(key,{title,body});
    return body;
  }
  function grid(body){const region=h("div",{class:"form-grid"});body.append(region);return region;}
  function setting(parent,store,key,title,control,getValue,full=false) {
    parent.append(fieldLabel(title,control,full));
    getters.push(()=>{
      if(control.disabled)return;
      const value=getValue();
      if(value===undefined||value==="")delete store[key];
      else store[key]=value;
    });
    return control;
  }
  function text(parent,store,key,title,initialValue,full=false) {
    const value=store[key]??initialValue??"";
    const control=input("",typeof value==="string"?value:"");
    return setting(parent,store,key,title,control,()=>control.value.trim(),full);
  }
  function textarea(parent,store,key,title,value) {
    const control=h("textarea",{value:store[key]??value??""});
    return setting(parent,store,key,title,control,()=>control.value.trim(),true);
  }
  function amount(parent,store,key,title,min,max,fallback) {
    const control=numberInput(store[key]??fallback,min,max);
    return setting(parent,store,key,title,control,()=>readNumber(control));
  }
  function selection(parent,store,key,title,options,fallback) {
    const control=select("",opt("Sin especificar",options),store[key]??fallback??"");
    return setting(parent,store,key,title,control,()=>control.value);
  }
  function toggle(parent,store,key,title,fallback) {
    const value=store[key]??fallback;
    const control=select("",[["","Sin especificar"],["yes","Sí"],["no","No"]],value==null?"":value?"yes":"no");
    return setting(parent,store,key,title,control,()=>control.value===""?undefined:control.value==="yes");
  }
  function measurement(parent,key,title,options) {
    const initialMeasure=data[key]||{};
    const value=numberInput(initialMeasure.amount,0,1e9,"any");
    const unit=select("",Object.entries(options),initialMeasure.unit||Object.keys(options)[0]);
    const area=h("fieldset",{class:"measure-editor"},h("legend",{},title),h("div",{class:"form-grid"},
      fieldLabel("Cantidad",value),fieldLabel("Unidad",unit)));
    parent.append(area);
    getters.push(()=>{if(value.value==="")delete data[key];else data[key]={amount:Number(value.value),unit:unit.value};});
    return area;
  }
  function repeat(body,key,title,build,legacy=[]) {
    const widget=repeatEditor(title,data[key]??legacy,build,changed,{addTitle:"Añadir"});
    body.append(widget.element);
    getters.push(()=>{data[key]=widget.get();});
  }
  const details=grid(tab("general","Información general"));
  details.append(fieldLabel("Nombre en español",nameEs),fieldLabel("Nombre en inglés",nameEn));
  const descriptionTab=grid(tab("description","Descripción"));
  if(fields.paragraphs===undefined && typeof fields.description==="string")fields.paragraphs=[fields.description];
  if(Array.isArray(fields.paragraphs)&&fields.paragraphs.some(p=>typeof p!=="string")){
    descriptionTab.append(notice("La descripción original se conserva en su expediente. Puedes añadir una descripción de trabajo."));
    textarea(descriptionTab,data,"work_description","Descripción de trabajo");
  } else {
    const description=h("textarea",{value:Array.isArray(fields.paragraphs)?fields.paragraphs.join("\n\n"):""});
    setting(descriptionTab,fields,"paragraphs","Descripción",description,()=>description.value.trim().split(/\n\s*\n/).filter(Boolean),true);
  }
  if(category==="weapon"){
    selection(details,data,"weapon_category","Categoría de arma",weaponChoices);
    selection(details,data,"weapon_kind","Tipo de arma",weaponKinds);
    const propertyTab=tab("properties","Propiedades");
    const fieldsGrid=grid(propertyTab);
    const flags=Object.entries(vocab("properties")).map(([id,title])=>{
      const control=h("input",{type:"checkbox",checked:data.properties?.includes(id)});
      return {id,control,label:h("label",{class:"check-item"},control,title)};
    });
    propertyTab.prepend(h("fieldset",{class:"editor-set"},h("legend",{},"Propiedades del arma"),
      h("div",{class:"check-grid"},flags.map(flag=>flag.label))));
    getters.push(()=>{data.properties=flags.filter(flag=>flag.control.checked).map(flag=>flag.id);});
    measurement(fieldsGrid,"range_normal","Alcance normal",{ft:"Pies",m:"Metros"});
    measurement(fieldsGrid,"range_max","Alcance máximo",{ft:"Pies",m:"Metros"});
    text(fieldsGrid,data,"ammunition","Munición compatible");
    textarea(fieldsGrid,data,"restrictions","Restricciones y propiedades especiales");
    const magic=grid(tab("magic","Magia"));
    amount(magic,data,"attack_bonus","Bonificador al ataque",-30,30);
    amount(magic,data,"damage_bonus","Bonificador al daño",-30,30);
    text(magic,data,"magic_properties","Propiedades mágicas");
    toggle(magic,data,"attuned","Requiere sintonización");
    amount(magic,fields,"charges","Cargas",0,10000);
  }
  if(["weapon","armor","shield","equipment","tool","magic_item","vehicle","poison"].includes(category)){
    const economics=grid(tab("economy","Precio y peso"));
    measurement(economics,"cost","Precio",vocab("currencies"));
    measurement(economics,"weight","Peso",{lb:"Libras",kg:"Kilogramos"});
  }
  if(category==="armor"||category==="shield"){
    const defense=grid(tab("defense","Clase de armadura"));
    if(category==="armor"){
      selection(defense,data,"armor_category","Categoría de armadura",armorChoices);
      amount(defense,data,"base_ac","CA base",0,100);
      selection(defense,data,"dexterity","Modificador de Destreza",{none:"Sin modificador",full:"Completo",limited:"Con límite"});
      amount(defense,data,"dexterity_limit","Límite de Destreza",-10,30);
      amount(defense,data,"strength","Fuerza requerida",1,30);
      toggle(defense,data,"stealth_disadvantage","Desventaja en Sigilo");
    }else amount(defense,data,"ac_bonus","Bonificador de CA del escudo",-30,30);
    amount(defense,data,"magic_ac_bonus","Bonificador mágico de CA",-30,30);
  }
  if(category==="spell"){
    amount(details,fields,"level","Nivel del conjuro",0,9);
    selection(details,data,"school","Escuela de magia",vocab("schools"));
    const casting=grid(tab("casting","Lanzamiento"));
    text(casting,data,"casting_time","Tiempo de lanzamiento",fields.casting_time);
    selection(casting,data,"action","Acción requerida",{action:"Acción",bonus:"Acción adicional",reaction:"Reacción",long:"Tiempo extendido"});
    toggle(casting,data,"ritual","Ritual",fields.ritual);
    toggle(casting,data,"concentration","Concentración",fields.concentration);
    toggle(casting,data,"verbal","Componente verbal");
    toggle(casting,data,"somatic","Componente somático");
    toggle(casting,data,"material","Componente material");
    toggle(casting,data,"consumed","Consume materiales");
    text(casting,data,"material_text","Material concreto",fields.components,true);
    text(casting,data,"material_cost","Coste de materiales documentado");
    text(casting,data,"duration_text","Duración documentada",fields.duration);
    measurement(casting,"duration","Duración cuantificada",{round:"Asaltos",minute:"Minutos",hour:"Horas",day:"Días"});
    const targets=grid(tab("targets","Objetivos y área"));
    text(targets,data,"range_text","Alcance documentado",fields.range);
    measurement(targets,"range_normal","Distancia",{ft:"Pies",m:"Metros"});
    selection(targets,data,"area","Forma de área",{cone:"Cono",cube:"Cubo",cylinder:"Cilindro",line:"Línea",sphere:"Esfera"});
    amount(targets,data,"area_size","Distancia de área",0,10000);
    selection(targets,data,"area_unit","Unidad del área",{ft:"Pies",m:"Metros"});
    text(targets,data,"target","Objetivos válidos");
    selection(targets,data,"attack","Ataque de conjuro",{melee:"Cuerpo a cuerpo",ranged:"A distancia"});
    selection(targets,data,"save","Salvación",vocab("abilities"));
    textarea(grid(tab("scaling","Escalado")),data,"higher_levels","Regla de escalado",
      typeof fields.higher_levels==="string"?fields.higher_levels:
        Array.isArray(fields.higher_levels)&&fields.higher_levels.every(v=>typeof v==="string")?fields.higher_levels.join("\n"):"");
  }
  if(category==="creature"||category==="npc"){
    function taxonomy(key,title,library,raw){
      const options=ruleChoices(library);
      const fallback=Object.entries(options).find(([,label])=>String(label).toLowerCase()===String(raw).toLowerCase())?.[0];
      selection(details,data,key,title,options,fallback);
      if(raw&&!fallback&&!data[key])details.append(h("small",{class:"meta"},"Según la fuente · "+String(raw)));
    }
    taxonomy("size","Tamaño","size",fields.size);
    taxonomy("creature_type","Tipo","creature_type",fields.type);
    text(details,data,"subtype","Subtipo");
    taxonomy("alignment","Alineamiento","alignment",fields.alignment);
    amount(details,data,"armor_class","CA",0,10000,fields.armor_class);
    amount(details,data,"hit_points","PG",0,10000,fields.hit_points);
    text(details,data,"challenge","Valor de desafío",fields.challenge_rating!=null?String(fields.challenge_rating):"");
    amount(details,data,"xp","Experiencia",0,10000000,fields.xp);
    amount(details,data,"proficiency","Bonificador de competencia",0,30,fields.proficiency_bonus);
    const statTab=tab("stats","Características");
    const stats=h("div",{class:"ability-editor"});
    const abilities=data.abilities||{};
    const controls=Object.entries(vocab("abilities")).map(([id,title])=>{
      const known=abilities[id]||fields["abilities."+id]||{};
      const score=numberInput(known.score,1,30);
      const modifier=numberInput(known.modifier,-30,30);
      const advisory=h("small",{class:"meta",role:"status"});
      function redraw(){
        const scoreValue=readNumber(score);
        const expected=scoreValue===undefined?undefined:Math.floor((scoreValue-10)/2);
        const observed=readNumber(modifier);
        advisory.textContent=expected===undefined?"":observed!==undefined&&observed!==expected?
          "El modificador calculado es "+signed(expected):"Calculado "+signed(expected);
        advisory.classList.toggle("warning",observed!==undefined&&expected!==undefined&&observed!==expected);
      }
      score.addEventListener("input",redraw);
      modifier.addEventListener("input",redraw);
      redraw();
      stats.append(h("fieldset",{class:"measure-editor"},h("legend",{},title),
        fieldLabel("Puntuación",score),fieldLabel("Modificador",modifier),advisory));
      return {id,score,modifier};
    });
    statTab.append(stats);
    const hitDice=formulaEditor(data.hit_dice||[],changed);
    statTab.append(h("h3",{},"Dados de golpe"),hitDice.element);
    getters.push(()=>{
      data.abilities=Object.fromEntries(controls.filter(row=>row.score.value!=="").map(row=>[
        row.id,nonempty({score:readNumber(row.score),modifier:readNumber(row.modifier)}),
      ]));
      data.hit_dice=hitDice.get();
    });
    const movement=grid(tab("movement","Movimiento y sentidos"));
    text(movement,data,"speed_text","Movimiento documentado",fields.speed_text,true);
    text(movement,data,"senses","Sentidos",fields.senses_text);
    text(movement,data,"languages","Idiomas",fields.languages);
    text(movement,data,"skills","Habilidades",fields.skills_text);
    text(movement,data,"saving_throws","Salvaciones",fields.saving_throws_text);
    const traits=tab("traits","Rasgos y acciones");
    for(const [key,title,legacy] of [["traits","Rasgos",fields.special_abilities],["actions","Acciones",fields.actions],
      ["reactions","Reacciones",fields.reactions],["legendary_actions","Acciones legendarias",fields.legendary_actions]]){
      repeat(traits,key,title,row=>{
        const name=input("",row.name||"");
        const description=h("textarea",{value:row.text||""});
        return {element:h("div",{class:"form-grid"},fieldLabel("Nombre",name),fieldLabel("Descripción",description,true)),
          get:()=>({...row,id:row.id||freshId(),name:name.value,text:description.value})};
      },Array.isArray(legacy)?legacy:[]);
    }
    const defense=tab("resistances","Resistencias e inmunidades");
    repeat(defense,"resistances","Defensas frente al daño",row=>{
      const kind=select("",[["resistance","Resistencia"],["immunity","Inmunidad"],["vulnerability","Vulnerabilidad"]],row.kind||"resistance");
      const type=select("",opt("Seleccionar tipo",vocab("damage")),row.damage_type||"");
      const condition=input("",row.condition||"");
      return {element:h("div",{class:"form-grid"},fieldLabel("Defensa",kind),fieldLabel("Tipo de daño",type),
        fieldLabel("Condición",condition,true)),get:()=>({kind:kind.value,damage_type:type.value,condition:condition.value})};
    });
    const documented=grid(defense);
    text(documented,data,"resistance_text","Resistencias que figuran en la fuente",fields.damage_resistances_text);
    text(documented,data,"immunity_text","Inmunidades que figuran en la fuente",fields.damage_immunities_text);
  }
  if(["class","subclass","progression"].includes(category)){
    if(category==="class"){
      amount(details,data,"hit_die","Caras del dado de golpe",2,10000);
      text(details,data,"starting_gear","Equipo inicial");
      selection(details,data,"casting_profile","Perfil de lanzamiento",{none:"Sin magia",known:"Conjuros conocidos",
        prepared:"Conjuros preparados",pact:"Magia de pacto",custom:"Regla especial"});
    }
    if(category==="subclass")amount(details,fields,"level","Nivel de acceso",1,20);
    const progression=progressionEditor(data.progression||[],changed);
    tab("progression","Progresión").append(progression.element);
    getters.push(()=>{data.progression=progression.get();});
  }
  if(category==="table"){
    const tableTab=grid(tab("table","Tabla"));
    const columns=editorControl("column_keys","lines",fields.column_keys);
    const rows=editorControl("rows","grid",fields.rows,columns.get);
    setting(tableTab,fields,"column_keys","Columnas (una por línea)",columns.element,columns.get,true);
    setting(tableTab,fields,"rows","Filas",rows.element,rows.get,true);
    tableTab.addEventListener("click",event=>{if(event.target.closest("button"))changed();});
  }
  if(category==="magic_item"){
    text(details,fields,"rarity","Rareza");
    toggle(details,data,"attuned","Requiere sintonización");
    amount(details,fields,"charges","Cargas",0,10000);
  }
  if(["weapon","spell","creature","npc","poison","trap","hazard","magic_item","class_feature","racial_trait","feat"].includes(category)){
    const effects=effectsEditor(data.effects||[],changed,"damage");
    tab("effects","Daño y efectos").append(effects.element);
    getters.push(()=>{data.effects=effects.get();});
  }
  const requirements=requirementEditor(data.requirements||[],changed);
  const access=tab("requirements",category==="spell"?"Acceso y requisitos":"Requisitos y relaciones");
  const relations=relationEditor(category,reference,operation=>{
    queue.push(operation);changed();
    return ()=>{queue.splice(queue.indexOf(operation),1);changed();};
  });
  access.append(relations,requirements.element);
  getters.push(()=>{data.requirements=requirements.get();});
  const languages=grid(tab("translations","Traducciones"));
  const translationData=data.translations||{};
  for(const [lang,title] of [["es","Español"],["en","Inglés"]]){
    const stored=translationData[lang]||{};
    const translation=structuredClone(stored);
    const columns=h("fieldset",{class:"editor-set"},h("legend",{},title));
    const extraName=input("",stored.aliases?.join("; ")||"");
    textarea(columns,translation,"description","Descripción");
    text(columns,translation,"short_description","Descripción breve");
    selection(columns,translation,"state","Estado",vocab("translations"),"personal");
    text(columns,translation,"source","Procedencia");
    columns.append(fieldLabel("Nombres alternativos separados por punto y coma",extraName));
    languages.append(columns);
    getters.push(()=>{
      translation.aliases=extraName.value.split(";").map(n=>n.trim()).filter(Boolean);
      if(translation.description||translation.short_description||translation.aliases.length||translation.source)
        translationData[lang]=translation;
      else delete translationData[lang];
    });
  }
  getters.push(()=>{data.translations=translationData;});
  const nav=h("div",{class:"sheet-tabs"});
  function switchTab(key) {
    for(const [k,item] of tabs)item.body.hidden=k!==key;
    for(const el of nav.querySelectorAll("button"))el.setAttribute("aria-selected",String(el.dataset.tab===key));
  }
  nav.append(h("div",{class:"tabs",role:"tablist","aria-label":"Campos de la ficha"},[...tabs].map(([key,{title}])=>
    h("button",{type:"button",role:"tab","data-tab":key,onclick:()=>switchTab(key)},title))));
  switchTab("general");
  const submit=h("button",{type:"submit",class:"primary"},"Guardar borrador");
  function formValues(){
    for(const apply of getters)apply();
    return {name_es:nameEs.value.trim(),name_en:nameEn.value.trim(),fields:{...fields,studio_profile:data}};
  }
  form.addEventListener("submit",async event=>{
    event.preventDefault();
    messages.replaceChildren();
    if(!nameEs.value.trim()&&!nameEn.value.trim()){
      switchTab("general");nameEs.focus();
      messages.append(notice("Escribe un nombre antes de guardar."));return;
    }
    submit.disabled=true;
    try {await onSave(formValues(),queue);}
    catch(error){messages.append(notice(error.message));messages.scrollIntoView({block:"nearest"});}
    finally {submit.disabled=false;}
  });
  form.addEventListener("invalid",event=>{
    const tabEntry=[...tabs].find(([,item])=>item.body.contains(event.target));
    if(tabEntry)switchTab(tabEntry[0]);
  },true);
  form.append(nav,...[...tabs.values()].map(item=>item.body),messages,h("div",{class:"editor-footer"},
    submit,onImpact&&act("Previsualizar impacto",async()=>{
      const impact=await onImpact(formValues());
      messages.replaceChildren(h("h3",{},"Variantes afectadas"),impact.variants.length?bodyList(impact.variants.map(row=>
        row.name+" · "+row.changes.map(field=>unifiedLabels[field.field]||field.field).join(", "))):
        h("p",{},"Las variantes personales conservan sus valores con estos cambios."));
      messages.scrollIntoView({block:"nearest"});
    }),act("Cancelar",async()=>{
      if(ui.dirty&&!await confirmChange("Descartar los cambios","Se recuperará la última versión guardada."))return;
      ui.dirty=false;
      location.hash=reference?href("ficha",{ref:reference}):href("fichas",{category,view:"drafts"});
    }),dirty));
  return form;
}

const signed=value=>value>=0?"+"+value:String(value);

function sourceParameters(source,extra={}) {
  return {id:source.id,revision:source.revision_id,...extra};
}

function sheetFacts(category,fields,p) {
  const quantity=(value,units=vocab("units"))=>measureText(value,units);
  const terms=p.hit_dice?.length?termsText(p.hit_dice):null;
  const byCategory={
    weapon:[["Categoría",weaponChoices[p.weapon_category]],["Tipo de arma",weaponKinds[p.weapon_kind]],
      ["Daño",damageSummary(p.effects)],["Propiedades",p.properties?.map(key=>vocab("properties")[key]).join(", ")],
      ["Alcance normal",quantity(p.range_normal)],["Alcance máximo",quantity(p.range_max)]],
    armor:[["Categoría",armorChoices[p.armor_category]],["CA base",p.base_ac],
      ["Destreza",p.dexterity==="limited"?"Hasta "+signed(p.dexterity_limit??0):({none:"Sin modificador",full:"Completa"})[p.dexterity]],
      ["Fuerza requerida",p.strength],["Desventaja en Sigilo",triText(p.stealth_disadvantage)]],
    shield:[["Bonificador de CA",p.ac_bonus===undefined?null:signed(p.ac_bonus)]],
    spell:[["Nivel",fields.level===0?"Truco":fields.level],["Escuela",vocab("schools")[p.school]||fields.school],
      ["Lanzamiento",p.casting_time||fields.casting_time],["Alcance",quantity(p.range_normal)||p.range_text||fields.range],
      ["Duración",quantity(p.duration)||p.duration_text||fields.duration],["Concentración",triText(p.concentration??fields.concentration)],
      ["Ritual",triText(p.ritual??fields.ritual)],["Daño",damageSummary(p.effects)]],
    creature:[["Tamaño",ruleChoices("size")[p.size]||fields.size],["Tipo",ruleChoices("creature_type")[p.creature_type]||fields.type],
      ["Alineamiento",ruleChoices("alignment")[p.alignment]||fields.alignment],
      ["Desafío",p.challenge??fields.challenge_rating],["Experiencia",p.xp??fields.xp],
      ["CA",p.armor_class??fields.armor_class],["Puntos de golpe",p.hit_points??fields.hit_points],
      ["Dados de golpe",terms],["Movimiento",p.speed_text||fields.speed_text],["Competencia",p.proficiency??fields.proficiency_bonus]],
    class:[["Dado de golpe",p.hit_die?"d"+p.hit_die:fields.hit_dice],["Equipo inicial",p.starting_gear]],
    subclass:[["Nivel de acceso",fields.level]],magic_item:[["Rareza",fields.rarity],["Cargas",fields.charges]],
  };
  return [...(byCategory[category]||[]),["Precio",quantity(p.cost,vocab("currencies"))],["Peso",quantity(p.weight)]]
    .filter(([,value])=>["number","string"].includes(typeof value)&&value!=="");
}

function sheetReading(result,reference) {
  const {category,data,draft,provenance}=result;
  const fields=data.fields,p=fields.studio_profile||{};
  const facts=sheetFacts(category,fields,p);
  const abilityRows=Object.entries(vocab("abilities")).flatMap(([key,title])=>{
    const value=p.abilities?.[key]||fields["abilities."+key];
    return value?.score==null?[]:[[title,value]];
  });
  const descriptions=p.work_description?[p.work_description]:Array.isArray(fields.paragraphs)?
    fields.paragraphs.filter(p=>typeof p==="string"):typeof fields.description==="string"?[fields.description]:[];
  const issues=result.findings||[];
  const documentLinks=(result.documents||[]).map(row=>h("li",{},sheetLink("candidate:"+ui.revision+"/"+row.id,
    book(row.source_id)+" · p. "+(row.printed||row.physical)),smaller(label(row.resolution))));
  const crate=h("div",{class:"sheet-reading"});
  const details=h("div",{class:"stack"});
  if(issues.length)details.append(h("div",{class:"notice warning"},h("strong",{},"Requiere revisión"),
    h("ul",{},issues.map(message=>h("li",{},message)))));
  if(result.stale_translations?.length)details.append(notice("La descripción original ha cambiado. Revisa las traducciones vinculadas."));
  if(provenance?.id && result.normalizations?.length)details.append(h("p",{class:"notice"},
    result.normalizations.every(x=>x.confidence==="page_checked")?"Valores cotejados con la página. ":
      "La ficha muestra propuestas de lectura. ",
    link("expediente","Consultar los valores extraídos",sourceParameters(provenance))));
  if(facts.length)details.append(h("dl",{class:"sheet-facts"},facts.map(([title,value])=>
    h("div",{},h("dt",{},title),h("dd",{},value)))));
  if(abilityRows.length)details.append(h("div",{class:"stat-strip"},abilityRows.map(([name,value])=>
    h("div",{},h("small",{},name),h("strong",{},value.score),
      h("span",{class:value.modifier!==Math.floor((value.score-10)/2)?"warning":""},
        Number.isFinite(value.modifier)?"("+signed(value.modifier)+")":"")))));
  if(descriptions.length)details.append(h("section",{class:"sheet-prose"},h("h2",{},"Descripción"),descriptions.map(text=>h("p",{},text))));
  for(const [key,title,legacy] of [["traits","Rasgos",fields.special_abilities],["actions","Acciones",fields.actions],
    ["reactions","Reacciones",fields.reactions],["legendary_actions","Acciones legendarias",fields.legendary_actions]]){
    const rows=p[key]||legacy;
    if(Array.isArray(rows)&&rows.some(row=>row?.name||row?.text))details.append(h("section",{class:"sheet-prose"},h("h2",{},title),
      ...rows.filter(row=>row?.name||row?.text).map(row=>h("div",{},h("h3",{},row.name),h("p",{},row.text)))));
  }
  if(p.progression?.length)details.append(h("section",{},h("h2",{},"Progresión"),
    table(["Nivel","Competencia","Rasgos","Recursos","Trucos","Conjuros"],
      p.progression.map(row=>[row.level,row.proficiency,row.features,row.resources,row.cantrips,row.spells]))));
  if(Array.isArray(fields.rows)&&Array.isArray(fields.column_keys)&&fields.column_keys.length)
    details.append(table(fields.column_keys,fields.rows.map(row=>row.map(cell=>
      typeof cell==="object"?null:cell)),"Tabla de la ficha"));
  if(!details.childElementCount)details.append(empty("La ficha aún no tiene datos estructurados de consulta."));
  const related=h("div",{class:"panel-body stack"});
  if(provenance?.source_id)related.append(h("p",{},book(provenance.source_id),provenance.printed?" · p. "+provenance.printed:""));
  if(provenance?.id)related.append(h("div",{class:"actions"},
    link("cotejo","Cotejar ficha",sourceParameters(provenance),"button"),
    link("expediente","Expediente avanzado",sourceParameters(provenance),"button")));
  if(documentLinks.length)related.append(h("details",{},h("summary",{},"Expedientes vinculados"),h("ul",{},documentLinks)));
  if(draft?.source_ref)related.append(h("p",{},sheetLink(draft.source_ref,"Abrir la ficha de origen")));
  const linksHost=h("div",{class:"stack"});
  request("/api/links",{ref:reference}).then(result=>{
    const privateLinks=result.drafts.filter(row=>row.active).map(row=>h("li",{},sheetLink(
      row.source===reference?row.target:row.source,row.other),smaller(ui.info.links[row.kind]?.[0]||"Vínculo")));
    const publishedLinks=(result.canonical?.rows||[]).map(row=>h("li",{},sheetLink("canonical:"+
      (row.source===reference.slice(10)?row.target:row.source),row.other)));
    if(privateLinks.length||publishedLinks.length)linksHost.replaceChildren(h("ul",{},privateLinks,publishedLinks));
    else linksHost.replaceChildren(h("p",{class:"meta"},"Sin vínculos registrados."));
  }).catch(error=>linksHost.replaceChildren(notice(error.message)));
  const side=h("aside",{class:"stack"},panel("Procedencia",null,related),panel("Relaciones",null,
    h("div",{class:"panel-body"},linksHost,link("relaciones","Consulta avanzada",{ref:reference},"text-button"))));
  crate.append(details,side);
  return crate;
}

function lifecycle(result,reference) {
  const draft=result.draft;
  const purpose={hide:"Ocultar",archive:"Archivar",deactivate:"Desactivar",discard:"Descartar",purge:"Eliminar definitivamente",
    reject:"Rechazar",approve:"Aprobar en Studio",restore:"Restaurar"};
  const dependencies=draft.dependencies||[];
  const active=["draft","hidden"].includes(draft.state);
  const actions=active?["approve","reject","hide","archive","deactivate","discard"]:["restore"];
  if(draft.scope==="proposal")actions.splice(actions.indexOf("approve"),actions.includes("approve")?1:0);
  if(draft.state==="discarded"&&draft.scope!=="proposal"&&!dependencies.length)actions.push("purge");
  async function run(action,version=draft.version) {
    const destructive=action==="purge";
    const disabledByDeps=["archive","deactivate","discard","purge"].includes(action)&&dependencies.length;
    if(disabledByDeps)throw new Error("Verifica las relaciones y las fichas dependientes antes de cambiar el estado.");
    if(action!=="approve"&&!await confirmChange(purpose[action],"Se guardará la decisión en el historial privado de Studio.",destructive))return;
    const updated=await request("/api/draft",{},{
      id:draft.id,version:draft.version,action,restore_version:version,reason:purpose[action],
      confirmation:destructive?"ELIMINAR":undefined,
    });
    notify(destructive?"Ficha personal eliminada.":"Decisión guardada en Studio.");
    if(updated.purged)location.hash=href("fichas",{category:result.category,view:"drafts"});
    else await render();
  }
  const activeAction=actions.map(action=>act(purpose[action],()=>run(action),action==="purge"?"danger":""));
  const advisory=draft.scope!=="proposal"&&active&&(result.approval_findings||[]).length?
    h("details",{},h("summary",{},"Requisitos pendientes para aprobar"),h("ul",{},
      result.approval_findings.map(message=>h("li",{},message)))):null;
  const history=table(["Versión","Fecha","Decisión","Cambios"],draft.history.map(row=>[
    row.version,day(row.created),row.reason,h("details",{},h("summary",{},"Comparar"),
      h("div",{class:"comparison"},h("section",{},h("h3",{},"Antes"),valueTree(Object.fromEntries(
        Object.entries(row.changes||{}).map(([field,value])=>[field,value.before])))),
      h("section",{},h("h3",{},"Después"),valueTree(Object.fromEntries(
        Object.entries(row.changes||{}).map(([field,value])=>[field,value.after]))))),
      sheetLink(reference,"Consultar esta versión",{version:row.version},"button"),
      act("Restaurar esta versión",()=>run("restore",row.version))),
  ]));
  const links=dependencies.length?h("details",{},h("summary",{},"Elementos dependientes"),
    h("ul",{},dependencies.map(row=>h("li",{},sheetLink(row.source===reference?row.target:row.source,
      row.name||ui.info.links[row.kind]?.[0]||"Ficha vinculada"))))):null;
  return panel("Versiones y decisiones",null,h("div",{class:"panel-body stack"},h("div",{class:"actions"},activeAction),
    advisory,links,h("details",{},h("summary",{},"Historial de versiones"),history)));
}

async function studioSheet(container,params) {
  const reference=params.get("ref");
  const mode=params.get("mode")||"read";
  const edition=params.get("edition");
  if(!reference&&!params.get("category")){
    const category=select("category",opt("Seleccionar categoría",ui.info.categories),"",{required:true});
    container.append(heading("Nueva ficha","Selecciona el tipo de contenido que vas a preparar."),
      h("form",{class:"panel panel-body form-grid",onsubmit:event=>{
        event.preventDefault();location.hash=href("ficha",{category:category.value,mode:"edit"});
      }},fieldLabel("Categoría",category),h("div",{class:"actions"},h("button",{type:"submit",class:"primary"},"Abrir formulario"))));
    return;
  }
  const loaded=reference?await request("/api/studio/sheet",{revision:ui.revision,ref:reference,edition,version:params.get("version")}):
    {category:params.get("category"),data:{name_es:"",name_en:"",fields:{}}};
  const {category,data,draft,provenance}=loaded;
  if(!ui.info.categories[category])throw new Error("Selecciona una categoría de la biblioteca.");
  const editing=mode==="edit"||mode==="variant"||mode==="duplicate"||!reference;
  const scope=mode==="variant"?"variant":mode==="duplicate"?"homebrew":draft?.scope||(reference?"proposal":"homebrew");
  const sourceRef=loaded.configuration?loaded.base_ref:reference;
  if(reference&&mode==="edit"&&!draft){
    const existing=loaded.drafts?.find(item=>item.scope==="proposal"&&(item.edition||null)===edition);
    if(existing){history.replaceState(null,"",href("ficha",{ref:"draft:"+existing.id,mode:"edit"}));return render();}
  }
  const lookup=link("fichas",cat(category),{category,view:draft?"drafts":undefined},"text-button");
  const title=data.name_es||data.name_en||entityNames[category]||"Nueva ficha";
  const subtitle=[cat(category),draft?label(draft.scope):sourceRef?label(provenance?.status||"documented"):"Homebrew"].join(" · ");
  const buttons=[];
  if(reference&&!editing){
    if(!loaded.configuration&&!loaded.historical_version&&(!draft||["draft","hidden"].includes(draft.state)))
      buttons.push(sheetLink(reference,"Editar",{mode:"edit",edition},"primary button"));
    if(!loaded.configuration)buttons.push(sheetLink(reference,"Duplicar",{mode:"duplicate",edition},"button"));
    if(!loaded.historical_version)buttons.push(sheetLink(reference,"Crear variante",{mode:"variant",edition},"button"));
  }
  container.append(h("div",{class:"sheet-origin"},lookup),heading(title,subtitle,buttons));
  if(editing){
    if(draft&&mode==="edit"&&!["draft","hidden"].includes(draft.state)){
      container.append(notice("Restaura la ficha antes de editarla."),sheetLink(reference,"Volver a la ficha",{},"button"));return;
    }
    if(!["weapon","armor","shield","spell","creature","class","subclass","magic_item","table"].includes(category))
      container.append(notice("Esta categoría admite nombre, descripción, traducciones y los campos disponibles en cada pestaña."));
    const initial=mode==="duplicate"?{...data,name_es:title+" (copia)"}:data;
    const editingDraft=draft&&mode==="edit";
    container.append(typedForm(initial,category,editingDraft?reference:null,async(values,links)=>{
      const saved=await request("/api/studio/sheet",{},{
        id:editingDraft?draft.id:undefined,version:editingDraft?draft.version:undefined,
        scope,category,source_ref:editingDraft?undefined:sourceRef,data:values,links,edition,revision:ui.revision,
      });
      notify(saved.findings.length?"Borrador guardado. Hay campos por revisar.":"Borrador guardado.");
      ui.dirty=false;
      const destination=href("ficha",{ref:"draft:"+saved.draft.id});
      if(location.hash===destination)await render();else location.hash=destination;
    },reference&&!loaded.configuration?values=>request("/api/studio/impact",{},{
      ref:sourceRef,data:values,edition,revision:ui.revision,
    }):null));
    return;
  }
  if(data.name_en&&data.name_en!==title)container.append(h("p",{class:"sheet-subtitle"},data.name_en));
  if(loaded.unified)container.append(unifiedSheet(loaded,reference,params.get("compare")));
  else if(loaded.configuration)container.append(variantComparison(loaded));
  else container.append(sheetReading(loaded,reference));
  if(loaded.changes&&draft){
    container.append(variantComparison(loaded,!loaded.historical_version&&["draft","hidden"].includes(draft.state)?async(field)=>{
      await request("/api/studio/sheet",{},{id:draft.id,version:draft.version,data,revision:ui.revision,inherit_field:field});
      await render();
    }:null));
    if(!loaded.historical_version&&["draft","hidden"].includes(draft.state))
      container.append(act("Volver a heredar los campos de la base",async()=>{
        if(!await confirmChange("Restaurar herencia","Se guardará una nueva versión con los campos que aporta la base."))return;
        await request("/api/studio/sheet",{},{id:draft.id,version:draft.version,data,revision:ui.revision,restore_inheritance:true});
        await render();
      }));
  }
  if(loaded.historical_version)container.append(sheetLink(reference,"Abrir versión de trabajo",{},"button"));
  else if(draft)container.append(lifecycle(loaded,reference));
}

const reviewTitles={correct:"Confirmar lectura",confirmed_extraction:"Confirmar extracción correcta",
  extraction_error:"Registrar error de extracción",erratum:"Registrar errata documental",compare:"Contrastar otra fuente",
  correct_ability:"Corregir valor de trabajo",personal_exception:"Guardar excepción personal",
  reject:"Recomendar rechazo",pending:"Mantener pendiente",reopen:"Reabrir incidencia",undo:"Deshacer decisión",
  propose:"Propuesta de la revisión anterior",accept:"Propuesta confirmada",block:"Mantener bloqueado"};
const issueNames={ability_modifier_inconsistent:"Puntuación y modificador incompatibles",
  unresolved_dice_glyph:"Fórmula de dados por contrastar",prose_geometry_conflict:"Diferencia entre texto y medidas"};

async function studioReview(container,params) {
  const identifier=params.get("id"), revision=params.get("revision")||ui.revision;
  const result=await request("/api/studio/review",{id:identifier,revision});
  const source={id:identifier,revision_id:revision};
  const reference="candidate:"+revision+"/"+identifier;
  const record=await request("/api/candidate",{id:identifier,revision});
  const frame=h("div",{class:"review viewer-resized"});
  const doc=viewer(record);
  doc.element.hidden=true;
  frame.append(doc.element);
  frame.classList.add("viewer-closed");
  frame.style.setProperty("--viewer",(pref("split",108)/100)+"fr");
  const actions=[
    sheetLink(reference,"Volver a la ficha",{},"button"),
    link("expediente","Expediente avanzado",sourceParameters(source),"button"),
  ];
  async function evidence(issue){
    if(!issue&&!doc.element.hidden){
      doc.element.hidden=true;frame.classList.add("viewer-closed");return;
    }
    doc.element.hidden=false;frame.classList.remove("viewer-closed");
    const locators=issue?await request("/api/evidence",{id:identifier,revision,field:issue.field}):[];
    await doc.show(locators[0]||issue||record);
  }
  actions.push(act("Mostrar u ocultar PDF",()=>evidence()));
  const issues=h("div",{class:"stack"});
  function draw(state){
    issues.replaceChildren(...(state.issues.length?state.issues.map(issue=>{
      const discrepancy=issue.code==="ability_modifier_inconsistent";
      const printed=issue.observed;
      const effective=issue.effective;
      const decisionStatus=issue.state==="corrected"?"Corregida en la versión de trabajo":
        issue.state==="exception"?"Excepción personal · revisión oficial abierta":
          issue.state==="rejected"?"Rechazo local propuesto":"Incidencia abierta";
      const options=Object.entries(ui.info.editor.review_actions).filter(([key])=>
        ((key!=="correct_ability"&&key!=="personal_exception")||discrepancy)&&(key!=="undo"||effective));
      const action=select("action",[["","Seleccionar acción"],...options.map(([key])=>[key,reviewTitles[key]])],"",{required:true});
      const reason=reasonInput(), cite=input("reference","",{maxlength:4000});
      const score=numberInput(discrepancy?printed?.score:undefined,1,30);
      const modifier=numberInput(discrepancy?printed?.modifier:undefined,-30,30);
      const correction=h("div",{class:"form-grid span"},fieldLabel("Puntuación de trabajo",score),
        fieldLabel("Modificador",modifier),h("small",{class:"meta span",role:"status"}));
      const consequence=h("p",{class:"notice span",role:"status"});
      const citeLabel=fieldLabel("Referencia de la evidencia",cite,true);
      const output=h("p",{class:"critical span",role:"alert"});
      function redraw(){
        const key=action.value;
        const requires=["erratum","compare","correct_ability"].includes(key);
        citeLabel.hidden=!requires;
        cite.required=requires;
        correction.hidden=!["correct_ability","personal_exception"].includes(key);
        modifier.disabled=key==="correct_ability";
        const scoreValue=readNumber(score);
        const derived=scoreValue===undefined?undefined:Math.floor((scoreValue-10)/2);
        if(modifier.disabled&&derived!==undefined)modifier.value=derived;
        correction.lastChild.textContent=derived===undefined?"":scoreValue+" corresponde a "+signed(derived)+
          ". La puntuación y el modificador impresos se conservan.";
        consequence.hidden=!key;
        consequence.textContent=ui.info.editor.review_actions[key]||"";
      }
      action.addEventListener("change",redraw);
      score.addEventListener("input",redraw);
      redraw();
      const save=h("button",{type:"submit",class:"primary"},"Guardar decisión");
      const form=h("form",{class:"form-grid",onsubmit:async event=>{
        event.preventDefault();
        save.disabled=true;
        try {
          const updated=await request("/api/studio/review",{},{
            id:identifier,revision,candidate:identifier,issue:issue.id,action:action.value,
            previous:issue.history[0]?.id??null,reason:reason.value,reference:cite.value,
            score:readNumber(score),modifier:readNumber(modifier),
          });
          notify("Decisión guardada.");draw(updated);
        }catch(error){output.textContent=error.message;}finally{save.disabled=false;}
      }},fieldLabel("Acción de revisión",action,true),consequence,correction,citeLabel,fieldLabel("Justificación",reason,true),
        output,h("div",{class:"actions span"},save));
      return panel(issueNames[issue.code]||"Dato pendiente de cotejo",null,h("div",{class:"panel-body stack"},
        h("div",{class:"state-line"},chip(decisionStatus,issue.state==="corrected"?"good":"warning"),status(issue.severity)),
        discrepancy&&h("dl",{class:"sheet-facts"},h("div",{},h("dt",{},"Lectura documental"),
          h("dd",{},vocab("abilities")[issue.field.split(".").at(-1)]+" "+printed.score+" ("+signed(printed.modifier)+")")),
        h("div",{},h("dt",{},"Modificador según la regla"),h("dd",{},signed(Math.floor((printed.score-10)/2))))),
        effective&&h("p",{class:"notice"},(reviewTitles[effective.action]||"Decisión anterior")+
          " · "+(ui.info.editor.review_actions[effective.action]||effective.reason)),
        issue.reading&&issue.reading.id!==effective?.id&&h("p",{class:"meta"},"Lectura · "+reviewTitles[issue.reading.action]),
        discrepancy&&h("p",{class:"meta"},"La conformidad con el impreso y la coherencia reglamentaria se revisan por separado. "+
          "La aptitud documental pertenece a la auditoría de la revisión."),
        h("div",{class:"actions"},act("Ver evidencia del campo",()=>evidence(issue)),
          issue.correction?.data?.draft_id&&sheetLink("draft:"+issue.correction.data.draft_id,"Abrir versión de trabajo",{},"button")),
        form,
        issue.history.length?h("details",{},h("summary",{},"Historial de decisiones"),h("ol",{},issue.history.map(entry=>
          h("li",{},h("strong",{},reviewTitles[entry.action]||"Revisión")," · "+day(entry.created),h("p",{},entry.reason))))):null));
    }):[empty("La revisión documental no registra incidencias para esta ficha.")]));
  }
  frame.append(issues);
  container.append(heading(result.name,book(record.source_id)+" · p. "+(record.printed||record.physical),actions),frame);
  draw(result);
}

async function normalizationPage(container) {
  const list=h("div",{class:"panel"});
  const source=select("",opt("Todos los manuales",ui.info.books),"");
  const description="Previsualiza lecturas alternativas de dados y unidades. Los lotes crean propuestas privadas con su evidencia.";
  async function load(page=1){
    const result=await request("/api/studio/normalizations",{revision:ui.revision,manual:source.value,page});
    const selected=new Set();
    const save=act("Crear propuestas seleccionadas",async()=>{
      const items=result.rows.filter(row=>selected.has(row.id)).map(row=>({id:row.id,digest:row.digest}));
      const resultBatch=await request("/api/studio/normalizations",{},{revision:ui.revision,items});
      notify(count(resultBatch.results.filter(row=>row.status==="created").length)+" propuestas nuevas guardadas.");
      await load(page);
    },"primary");
    save.disabled=true;
    const rows=result.rows.map(row=>{
      const box=h("input",{type:"checkbox","aria-label":"Seleccionar "+row.name,onchange:event=>{
        if(event.target.checked)selected.add(row.id);else selected.delete(row.id);save.disabled=!selected.size;
      }});
      box.disabled=!["entity","partial"].includes(row.kind);
      return [box,link("expediente",row.name,{id:row.id}),book(row.source_id)+" · "+(row.printed||row.physical),
        h("ul",{},row.changes.map(change=>h("li",{},change.original+" → "+change.proposal))),
        row.changes.every(change=>change.confidence==="page_checked")?"Página cotejada":"Coincidencia de formato"];
    });
    list.replaceChildren(table(["Elegir","Ficha","Manual y página","Lectura propuesta","Evidencia"],rows),
      studioPager(result,load),h("div",{class:"panel-body"},save));
  }
  source.addEventListener("change",()=>load().catch(error=>notify(error.message,true)));
  container.append(heading("Normalización documental",description),h("div",{class:"utility-filter"},fieldLabel("Manual",source)),list);
  await load();
}

async function translationsPage(container) {
  const category=select("",opt("Todas",ui.info.categories),"");
  const results=h("div",{class:"stack"});
  async function load(page=1){
    const data=await request("/api/studio/translations",{category:category.value,page});
    const checks=new Set();
    const apply=act("Guardar traducciones propuestas",async()=>{
      const items=data.proposals.filter(row=>checks.has(row.id));
      const completed=await request("/api/studio/translations",{},{items});
      notify(count(completed.applied)+" traducciones guardadas para revisar.");
      await load(page);
    },"primary");
    apply.disabled=true;
    const tableRows=data.proposals.map(row=>[
      h("input",{type:"checkbox","aria-label":"Seleccionar "+row.name,onchange:event=>{
        if(event.target.checked)checks.add(row.id);else checks.delete(row.id);apply.disabled=!checks.size;
      }}),
      sheetLink("draft:"+row.id,row.name),row.target,
    ]);
    function numberPair(n,total){return count(n)+" de "+count(total);}
    results.replaceChildren(panel("Cobertura",null,table(["Contenido","Nombres en español","Nombres en inglés",
      "Descripciones en español","Descripciones en inglés"],[
      ["Compendio",numberPair(data.active.es,data.active.total),numberPair(data.active.en,data.active.total),
        "Sin inventario contrastado","Sin inventario contrastado"],
      ["Fichas privadas",numberPair(data.workspace.es,data.workspace.total),numberPair(data.workspace.en,data.workspace.total),
        numberPair(data.workspace.description_es,data.workspace.total),numberPair(data.workspace.description_en,data.workspace.total)],
    ])),panel("Propuestas del glosario local","Coincidencias exactas de nombre y categoría. Cada propuesta se guarda pendiente de revisión.",
      [tableRows.length?table(["Elegir","Ficha","Nombre propuesto"],tableRows):empty("Esta página no contiene coincidencias pendientes."),
        studioPager({total:data.workspace.total,page,limit:data.limit},load),
        h("div",{class:"panel-body"},apply)]));
  }
  category.addEventListener("change",()=>load().catch(error=>notify(error.message,true)));
  container.append(heading("Traducciones","Edita los nombres y las descripciones desde la ficha. Revisa aquí la cobertura y las propuestas locales.",
    [link("glosario","Abrir glosario",{},"button")]),h("div",{class:"utility-filter"},fieldLabel("Categoría",category)),results);
  await load();
}

async function glossaryPage(container) {
  const body=h("div",{class:"stack"});
  const editor=h("div");
  const names={characteristic:"Característica",stat:"Estadística",rule:"Regla",magic:"Magia",damage_type:"Tipo de daño",
    weapon_property:"Propiedad de arma",...ui.info.categories};
  async function refresh(){
    const data=await request("/api/studio/glossary");
    body.replaceChildren(table(["Inglés","Español","Contexto","Procedencia",""],data.rows.map(row=>[
      row.english,row.spanish,names[row.context]||row.context,row.source,act("Editar",()=>edit(row)),
    ])));
  }
  function edit(row={}){
    const en=input("english",row.english||"",{required:true});
    const es=input("spanish",row.spanish||"",{required:true});
    const context=select("",opt("Seleccionar contexto",names),row.context||"",{required:true});
    const source=input("source",row.source||"",{required:true});
    const submit=h("button",{type:"submit",class:"primary"},"Guardar término");
    editor.replaceChildren(panel(row.id?"Editar término":"Nuevo término",null,
      h("form",{class:"form-grid panel-body",onsubmit:async event=>{
        event.preventDefault();submit.disabled=true;
        try {
          await request("/api/studio/glossary",{},{
            id:row.id,version:row.version??0,english:en.value,spanish:es.value,context:context.value,source:source.value,
          });
          editor.replaceChildren();await refresh();notify("Término guardado.");
        }catch(error){notify(error.message,true);}finally{submit.disabled=false;}
      }},fieldLabel("Inglés",en),fieldLabel("Español",es),fieldLabel("Contexto",context),
      fieldLabel("Procedencia",source),h("div",{class:"actions span"},submit,act("Cancelar",()=>editor.replaceChildren())))));
    en.focus();
  }
  container.append(heading("Glosario","Las equivalencias se aplican en su contexto. Revisa las propuestas antes de guardarlas.",
    [act("Nuevo término",()=>edit(),"primary")]),editor,h("div",{class:"panel"},body));
  await refresh();
}

async function studioHome(container) {
  const [data,local]=await Promise.all([
    request("/api/dashboard",{revision:ui.revision}),request("/api/drafts",{limit:5}),
  ]);
  const shortcuts=[
    ["spell","Conjuros","Encuentra conjuros o añade uno nuevo."],["creature","Criaturas","Consulta perfiles, acciones y defensas."],
    ["weapon","Armas","Revisa daño, propiedades y alcance."],["class","Clases","Gestiona progresiones y acceso a conjuros."],
  ];
  const sections=h("section",{class:"studio-openers"},h("h2",{},"Explorar el compendio"),
    ...shortcuts.map(([category,title,description])=>link("fichas",
      h("span",{class:"opener"},h("span",{},h("strong",{},title),smaller(description)),icon("arrow")),
      {category},"opener-link")));
  const focus=h("div",{class:"stack"},panel("Trabajo pendiente",null,h("div",{class:"panel-body"},
    smallRow("Incidencias críticas",data.severity?.critical,"incidencias",{severity:"critical"},"critical"),
    smallRow("Fichas bloqueadas",data.blocked,"catalogo",{status:"blocked"},"warning"),
    smallRow("Normalización documental","Ver propuestas","normalizaciones"),
    smallRow("Traducciones","Revisar cobertura","traducciones"))),
    panel("Cambios recientes",null,h("div",{class:"panel-body stack"},
      local.rows.length?h("ul",{},local.rows.map(row=>h("li",{},sheetLink("draft:"+row.id,row.name),smaller(cat(row.category))))):
        empty("Los borradores que guardes aparecerán aquí."),link("borradores","Ver todos los borradores ("+count(local.total)+")",{},"text-button"))));
  container.append(heading("Compendium Studio","Consulta el compendio y prepara tus cambios para las partidas de 2014.",
    [link("ayuda","Primeros pasos",{},"button"),link("ficha","Nueva ficha",{mode:"edit"},"primary button")]),
    h("div",{class:"studio-home"},sections,focus),h("details",{class:"home-advanced"},h("summary",{},"Estado del compendio"),
      h("div",{class:"inline"},chip(count(data.canonical)+" identidades del compendio"),
        chip(count(data.candidates)+" extracciones en revisión"),
        link("auditorias","Consultar auditorías",{},"button"))));
}

function firstSteps(container) {
  const steps=[
    ["Busca una ficha","Abre una categoría o usa Ctrl+K. Puedes buscar por su nombre en español o en inglés.","fichas","Abrir biblioteca"],
    ["Crea o edita una ficha","Usa Nueva ficha para crear homebrew. Abre una ficha existente y pulsa Editar para guardar una copia de trabajo.",
      "ficha","Crear una ficha"],
    ["Contrasta una fuente","Abre Cotejar ficha para ver la página o confirmar una lectura. Una corrección necesita su evidencia.",
      "incidencias","Ver incidencias"],
    ["Gestiona idiomas y versiones","Abre Traducciones desde la ficha para editar textos. Busca las versiones anteriores en su historial.",
      "traducciones","Abrir traducciones"],
  ];
  container.append(heading("Primeros pasos",null),h("div",{class:"guide-list"},steps.map(([title,text,path,label])=>
    h("section",{},h("h2",{},title),h("p",{},text),link(path,label,{},"button")))));
}

const editorRoutes={inicio:studioHome,fichas:studioLibrary,ficha:studioSheet,cotejo:studioReview,fuente:sourcePage,
  normalizaciones:normalizationPage,traducciones:translationsPage,glosario:glossaryPage,ayuda:firstSteps};

start();
