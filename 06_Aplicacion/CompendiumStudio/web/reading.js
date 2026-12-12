"use strict";

const sheetModules={
  summary:["Resumen",[],[]],
  progression:["Progresión",["level","parent","proficiency_bonus","resources","features"],["class_feature"]],
  traits:["Rasgos",["features","traits","trait_text","ability_bonuses","benefits"],["class_feature","racial_trait","racial_option"]],
  subclasses:["Subclases",["parent"],["subclass"]],
  competences:["Competencias",["proficiencies","armor_training","weapon_training","tool_training","skill_training",
    "saving_throw_training","proficiency_choices","saving_throws","skills","tools"],["proficiency","saving_throw"]],
  spells:["Conjuros",["caster","spellcasting"],["spell_access"]],
  resources:["Recursos",["resources","charges"],[]],
  gear:["Equipo inicial",["starting_equipment","equipment_choices"],["equipment"]],
  requirements:["Requisitos y multiclase",["requirements","prerequisites","multiclass"],["requires"]],
  variants:["Variantes y reglas opcionales",["variant","variant_names","variant_features"],["variant"]],
  translations:["Traducciones",[],[]],
  sources:["Fuentes",[],[]],
  history:["Historial",[],[]],
  statistics:["Estadísticas",["size","creature_type","alignment","armor_class","hit_points","hit_dice","abilities",
    "challenge","xp","saving_throws","skills","proficiency_bonus"],[]],
  movement:["Movimiento y sentidos",["speed","speed_text","senses","languages","size"],["language"]],
  senses:["Sentidos e idiomas",["senses","languages"],["language"]],
  actions:["Acciones",["actions"],[]],
  bonus:["Acciones adicionales",["bonus_actions"],[]],
  reactions:["Reacciones",["reactions"],[]],
  special:["Acciones especiales",["legendary_actions","lair","regional_effects"],[]],
  inventory:["Equipamiento",[],["equipment"]],
  resistances:["Resistencias",["resistances","immunities","vulnerabilities","conditions"],[]],
  casting:["Lanzamiento",["level","school","casting_time","range","range_text","components","material_text",
    "duration","duration_text","concentration","ritual","area_shape","area_size","target_count","spell_saves","higher_levels"],[]],
  effects:["Efectos",["effects","damage_scaling","healing_scaling","effect","duration","condition"],["damage_type"]],
  access:["Acceso",["requirements","spellcasting"],["spell_access","class","subclass"]],
  properties:["Propiedades",["weapon_category","weapon_kind","armor_category","base_ac","ac_bonus","dexterity",
    "dexterity_limit","strength","stealth_disadvantage","effects","properties","range_normal","range_max","cost","weight",
    "gear_category","attunement","attuned","attunement_detail","rarity","application","capacity","crew","passengers",
    "cargo_capacity","speed","attack_bonus","damage_bonus","magic_ac_bonus"],["equipment_category","property"]],
  options:["Opciones y herencia",["parent","language_choices","variant","variant_names"],["subrace","racial_option","variant"]],
  personality:["Personalidad",["personality","ideals","bonds","flaws"],[]],
  table:["Tabla",["table_fields","printed_columns"],[]],
  relations:["Relaciones",["parent","parent_entity"],["other","equipment","class","subclass","class_feature","racial_trait",
    "proficiency","saving_throw","language","requires","progression","damage_type","school"]],
};
const classTabs=["summary","progression","traits","subclasses","competences","spells","resources","gear","requirements"];
const creatureTabs=["summary","statistics","movement","senses","traits","actions","bonus","reactions","special",
  "resistances","spells","inventory"];
const subclassTabs=["summary","progression","traits","resources","competences","spells"];
const raceTabs=["summary","traits","movement","competences","options","requirements"];
const equipmentTabs=["summary","properties","effects","requirements"];
const categoryTabs={
  class:classTabs,subclass:subclassTabs,creature:creatureTabs,npc:creatureTabs,summon:creatureTabs,
  race:raceTabs,subrace:raceTabs,lineage:raceTabs,
  spell:["summary","casting","effects","access"],
  feat:["summary","requirements","traits","effects","relations"],
  background:["summary","competences","gear","traits","personality","options"],
  progression:["summary","progression","resources","relations"],
  class_feature:["summary","traits","requirements","spells","relations"],
  racial_trait:["summary","traits","requirements","spells","relations"],
  table:["summary","table","relations"],
};
const commonTabs=["variants","translations","sources","history"];
const summaryFields={
  class:["hit_die","starting_hp","later_hp","caster"],subclass:["parent","level","caster"],
  spell:["level","school","casting_time","range","duration","concentration","ritual"],
  creature:["challenge","armor_class","hit_points","size","creature_type","speed"],
  background:["skills","tools"],feat:["requirements"],table:["parent"],
  progression:["level","parent","proficiency_bonus"],race:["size","speed","creature_type"],
  weapon:["effects","weapon_category","range_normal","cost","weight"],
  armor:["base_ac","armor_category","cost","weight"],shield:["ac_bonus","cost","weight"],
};
const editModule={
  summary:"general",progression:"progression",traits:"traits",subclasses:"requirements",competences:"competences",
  spells:"requirements",resources:"progression",gear:"gear",requirements:"requirements",variants:"description",
  translations:"translations",statistics:"stats",movement:"movement",actions:"traits",casting:"casting",
  effects:"effects",access:"requirements",properties:"properties",resistances:"resistances",table:"table",
  senses:"movement",bonus:"traits",reactions:"traits",special:"traits",inventory:"requirements",
  options:"requirements",personality:"description",relations:"requirements",
};
const gearTabs=new Set(["weapon","armor","shield","equipment","tool","vehicle","poison","magic_item"]);
const readingScroll=new Map();

function readingTabsFor(category, fields) {
  let specific=categoryTabs[category]||(gearTabs.has(category)?equipmentTabs:["summary","traits","requirements","relations"]);
  if(category==="creature"||category==="subclass"){
    const optional={bonus:["bonus_actions"],reactions:["reactions"],special:["legendary_actions","lair","regional_effects"],
      spells:["spellcasting","caster"],competences:["proficiencies","proficiency_choices"]};
    specific=specific.filter(key=>!optional[key]||optional[key].some(field=>fields[field]?.value?.length||fields[field]?.value));
  }
  return [...specific,...commonTabs];
}

function keyboardTabs(nav,activate) {
  nav.addEventListener("keydown",event=>{
    const directions={ArrowLeft:-1,ArrowRight:1,Home:0,End:0};
    if(!Object.hasOwn(directions,event.key)||event.target.getAttribute("role")!=="tab")return;
    event.preventDefault();
    const tabs=[...nav.querySelectorAll('[role="tab"]')];
    const index=tabs.indexOf(event.target);
    const next=event.key==="Home"?0:event.key==="End"?tabs.length-1:(index+directions[event.key]+tabs.length)%tabs.length;
    activate(tabs[next].dataset.tab);
    tabs[next].focus({preventScroll:true});
  });
}

function privateReading(result) {
  const {category,data,provenance}=result;
  const profile=data.fields.studio_profile||{};
  const mark=provenance?{...provenance,candidate_id:provenance.id,revision:provenance.revision_id,page:provenance.physical}:null;
  const raw={...data.fields,...result.reading,...profile};
  for(const lang of ["es","en"]){
    if(profile.translations?.[lang]?.description)
      raw["description_"+lang]=profile.translations[lang].description.split(/\n\s*\n/);
  }
  if(profile.starting_gear)raw.starting_equipment=profile.starting_gear;
  if(profile.work_description)raw.description_es=[profile.work_description];
  if(!raw.description_es&&Array.isArray(raw.paragraphs))raw.description_es=raw.paragraphs;
  if(!raw.description_es&&typeof raw.description==="string")raw.description_es=[raw.description];
  if(raw.rows&&raw.column_keys){raw.table_rows=raw.rows;raw.table_columns=raw.column_keys;}
  const fields=Object.fromEntries(Object.entries(raw).filter(([key,value])=>
    Object.hasOwn(unifiedLabels,key)&&value!==null&&value!=="").map(([key,value])=>
      [key,{value,sources:mark?[mark]:[],alternatives:[],status:mark?"proposal":"available"}]));
  return {category,fields,sources:mark?[mark]:[],relations:[],versions:[],documents:result.documents||[]};
}

function sheetWorkbench(result,reference,params,extensions={}) {
  const profile=result.unified||privateReading(result),fields=profile.fields,category=result.category;
  const tabs=readingTabsFor(category,fields);
  const compact=true;
  const rules=(title,keys)=>fieldGroup(fields,title,keys,compact);
  const compare=params.get("compare"),edition=params.get("edition");
  let selected=tabs.includes(params.get("tab"))?params.get("tab"):compare?"sources":"summary";
  const rail=h("div",{class:"reading-tabs",role:"tablist","aria-label":"Secciones de la ficha"});
  const pane=h("section",{class:"reading-pane",id:"reading-panel",role:"tabpanel",tabindex:0});
  const detail=h("aside",{class:"reading-detail",hidden:true,"aria-label":"Detalle de la ficha relacionada"});
  const shell=h("div",{class:"reading-workbench"},h("div",{class:"reading-main"},rail,pane),detail);
  let detailTicket=0,detailTrigger=null;
  const detailBody=h("div",{class:"detail-body"});
  const width=input("detail-width",pref("sheet-detail-width",390),{type:"range",min:280,max:580,
    "aria-label":"Ancho del panel de detalle"});
  function resizeDetail(){
    shell.style.setProperty("--detail-width",width.value+"px");
    remember("sheet-detail-width",Number(width.value));
  }
  width.addEventListener("input",resizeDetail);
  resizeDetail();
  function closeDetail(restoreFocus=true){
    if(detail.hidden)return;
    detailTicket++;
    detail.hidden=true;
    shell.classList.remove("with-detail");
    if(restoreFocus&&detailTrigger?.isConnected)detailTrigger.focus({preventScroll:true});
  }
  const close=act("Cerrar detalle",()=>closeDetail(),"text-button");
  detail.append(h("div",{class:"detail-toolbar"},close,width),detailBody);
  shell.addEventListener("keydown",event=>{if(event.key==="Escape"&&!detail.hidden){event.preventDefault();closeDetail();}});

  function related(ref,title){
    return h("a",{href:href("ficha",{ref}),onclick:event=>{
      if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
      event.preventDefault();
      detailTrigger=event.currentTarget;
      const ticket=++detailTicket;
      detail.hidden=false;
      shell.classList.add("with-detail");
      detailBody.replaceChildren(empty("Cargando detalle…"));
      close.focus({preventScroll:true});
      request("/api/studio/sheet",{revision:ui.revision,ref,display:"compact"}).then(relatedResult=>{
        if(ticket!==detailTicket)return;
        const p=relatedResult.unified||privateReading(relatedResult);
        detailBody.replaceChildren(h("h2",{},localizedName(relatedResult.data.name_es,relatedResult.data.name_en)),
          h("p",{class:"meta"},cat(p.category)),
          sheetLink(ref,"Abrir ficha completa",{},"button"),
          fieldGroup(p.fields,"Datos principales",summaryFields[p.category]||["level","parent","cost","weight"],compact),
          h("div",{class:"sheet-prose"},localizedDescription(p.fields,true)));
      }).catch(error=>{if(ticket===detailTicket)detailBody.replaceChildren(notice(error.message));});
    }},title);
  }

  function narrative(item,title,teaser=false){
    if(!item||!Array.isArray(item.value)||!item.value.length)return null;
    const text=teaser?item.value[0].match(/^.{1,415}(?=\s|$)/s)?.[0]||item.value[0]:null;
    const expandable=teaser&&(item.value.length>1||text!==item.value[0]);
    return h("section",{class:"sheet-prose"},h("h2",{},title),
      (expandable?h("details",{class:"reading-narrative"},h("summary",{},
        h("span",{class:"narrative-preview"},text+(text===item.value[0]?"":"…")),
        h("span",{class:"text-button"},"Descripción completa")),
        item.value.map(line=>h("p",{},contentText(line)))):item.value.map(line=>h("p",{},contentText(line)))),
      !compact&&item.sources.length?provenanceDetails(item):null);
  }
  function localizedDescription(values=fields,teaser=false){
    const es=values.description_es,en=values.description_en;
    return [["es",es,en],["en",en,es]].map(([lang,selected,original])=>h("div",{class:"preferred-"+lang},
      !selected&&original?h("p",{class:"meta translation-pending preferred-"+lang},"Traducción pendiente"," · ",
        reference?sheetLink(reference,"Consultar original",{edition,tab:"translations"},"text-button"):null):null,
      narrative(selected||original,selected?"Descripción":lang==="en"?"Descripción · español":"Descripción · inglés",teaser)));
  }
  function workLinks(kind=null){
    const host=h("div",{class:"stack"});
    if(!reference)return host;
    request("/api/links",{ref:reference,revision:ui.revision}).then(data=>{
      const active=data.drafts.filter(row=>row.active&&(!kind||row.kind===kind));
      if(active.length)host.replaceChildren(h("h2",{},"Relaciones de trabajo"),bodyList(active.map(row=>
        related(row.source===reference?row.target:row.source,localizedName(row.name_es,row.name_en,row.other)))));
    }).catch(error=>host.replaceChildren(notice(error.message)));
    return host;
  }
  function relations(kinds, factory){
    if(!result.unified||!kinds.length)return null;
    const host=h("div",{class:"stack"},empty("Consultando relaciones…"));
    request("/api/studio/sheet-links",{revision:ui.revision,ref:reference,edition,kinds:kinds.join(",")}).then(data=>{
      const sections=factory?factory(data.rows):unifiedLinks({...profile,relations:data.rows},related);
      host.replaceChildren(...sections.filter(Boolean));
    }).catch(error=>host.replaceChildren(notice(error.message)));
    return host;
  }

  function sourceSection(){
    const children=[];
    if(profile.versions.length)children.push(panel("Versiones reglamentarias",null,h("div",{class:"panel-body"},
      bodyList(profile.versions.map(row=>h("div",{class:"inline"},
        sheetLink(reference,editionName(row.id),{edition:row.id,tab:"sources"},"text-button"),
        row.id!==profile.edition?sheetLink(reference,"Comparar",{edition:profile.edition,tab:"sources",compare:row.id},"button"):null))))));
    if(compare&&compare!==profile.edition&&result.unified){
      const box=h("div",{class:"panel"});
      request("/api/studio/sheet",{revision:ui.revision,ref:reference,edition:compare,display:"compact"}).then(other=>{
        const next=other.unified.fields;
        const keys=[...new Set([...Object.keys(fields),...Object.keys(next)])].filter(key=>
          unifiedLabels[key]&&JSON.stringify(fields[key]?.value)!==JSON.stringify(next[key]?.value));
        box.replaceChildren(table(["Campo",editionName(profile.edition),editionName(compare)],keys.map(key=>
          [unifiedLabels[key],displayRule(fields[key]?.value,key),displayRule(next[key]?.value,key)]),"Comparación de ediciones"));
      }).catch(error=>box.replaceChildren(notice(error.message)));
      children.push(box);
    }
    if(profile.sources.length)children.push(panel("Fuentes documentadas",null,h("div",{class:"panel-body stack"},
      bodyList(sourcesFor(profile.sources)),h("details",{},h("summary",{},"Avanzado · registros de origen"),
        table(["Fuente","Página","Registro","Alcance"],profile.sources.map(mark=>
          [sourceName(mark),mark.printed||mark.page,mark.version_id,mark.active===false?"Versión histórica":label(mark.kind)]))))));
    const documents=profile.documents.map(row=>link("expediente",sourceName(row)+" · p. "+(row.printed||row.physical),
      {id:row.id,revision:ui.revision},"text-button"));
    if(result.provenance?.id)documents.unshift(
      link("cotejo","Cotejar ficha",sourceParameters(result.provenance),"button"),
      link("expediente","Expediente avanzado",sourceParameters(result.provenance),"button"));
    if(documents.length)children.push(h("div",{class:"actions"},documents));
    if(compact){
      const observed=Object.entries(fields).filter(([,field])=>field.sources.length||field.alternatives.length);
      if(observed.length)children.push(h("details",{class:"panel panel-body"},h("summary",{},"Procedencia por campo"),
        observed.map(([key,field])=>h("div",{class:"field-audit"},h("strong",{},unifiedLabels[key]||key),provenanceDetails(field)))));
    }
    if(profile.relations_unresolved)children.push(h("p",{class:"meta"},
      count(profile.relations_unresolved)+" referencias con contexto pendiente."));
    return children;
  }

  function spellList(rows) {
    if(!rows.length)return [];
    const level=select("access-level",[["","Todos"],["unknown","Pendiente"],...Array.from({length:10},(_,i)=>
      [String(i),i===0?"Trucos":String(i)])],"");
    const kind=select("access-kind",[["","Todos"],["list","Lista de clase"],["feature","Rasgo o referencia"]],"");
    const host=h("div",{class:"stack"});
    const title=row=>row.context==="list"?"Lista de clase":row.context.includes("always_prepared")?"Siempre preparado":
      row.context.includes("expanded")?"Lista ampliada":"Rasgo o referencia documentada";
    function show(){
      const filtered=rows.filter(row=>(!level.value||(level.value==="unknown"?row.spell_level==null:
        row.spell_level===Number(level.value)))&&(!kind.value||(kind.value==="list"?row.context==="list":row.context!=="list")));
      host.replaceChildren(table(["Conjuro o acceso","Grado","Origen del acceso","Fuentes"],filtered.map(row=>
        [related("canonical:"+row.other,localizedName(row.name_es,row.name_en,row.name||cat(row.category))),row.spell_level===0?"Truco":row.spell_level,
          title(row),h("details",{},h("summary",{},"Fuentes"),bodyList(sourcesFor(row.sources)))]),"Acceso a conjuros"));
    }
    show();
    for(const input of [level,kind])input.addEventListener("change",show);
    return [h("div",{class:"library-filters"},fieldLabel("Grado de conjuro",level),fieldLabel("Tipo de acceso",kind)),host];
  }

  function featureDetail(feature){
    return act(feature.name,event=>{
      detailTicket++;
      detailTrigger=event.currentTarget;
      detail.hidden=false;
      shell.classList.add("with-detail");
      detailBody.replaceChildren(h("div",{class:"stack"},h("h2",{},feature.name),
        feature.level?h("p",{class:"meta"},"Nivel "+feature.level):null,
        feature.minimum_level?h("p",{class:"meta"},"Requiere nivel "+feature.minimum_level):null,
        h("p",{},feature.text||""),sourcesFor(feature.sources||[])));
      close.focus({preventScroll:true});
    },"text-button");
  }
  function recoveredSubclass(key){
    const levels=fields.subclass_levels?.value||[];
    if(!levels.length)return null;
    if(key==="progression")return table(["Nivel","Rasgos que se adquieren"],levels.map(row=>
      [row.level,bodyList(row.features.map(featureDetail))]),"Progresión de la subclase");
    if(key==="traits")return h("div",{class:"feature-list"},levels.map(row=>
      h("section",{class:"feature-entry"},h("h2",{},"Nivel "+row.level),bodyList(row.features.map(featureDetail)))));
    if(key==="resources"){
      const choices=levels.flatMap(row=>row.features).filter(feature=>feature.options?.length);
      return h("div",{class:"stack"},choices.map(feature=>h("section",{class:"stat-section"},
        h("h2",{},feature.name),h("div",{class:"resource-layout"},
          feature.choices?.length?table(["Nivel de clase","Opciones conocidas"],feature.choices.map(row=>
            [row.level,row.count]),"Elecciones por nivel"):null,
          h("div",{class:"feature-list"},feature.options.map(option=>h("div",{class:"feature-entry"},
            featureDetail(option),option.minimum_level?h("small",{class:"meta"},"Nivel "+option.minimum_level):null)))))));
    }
    return null;
  }

  function content(key){
    const [title,keys,kinds]=sheetModules[key];
    if(key==="summary"){
      const completion=profile.completion;
      if(compact&&category==="creature")return [
        Object.values(fields).some(field=>field.status==="blocked")?
          notice("Incidencia crítica. Consulta Fuentes antes de usar este perfil."):null,
        ...creatureOverview(fields),fields.traits?h("section",{class:"stat-section"},h("h2",{},"Rasgos"),
          creatureActions(fields.traits)):null,
        localizedDescription(fields,true),
      ];
      return [
        h("div",{class:"reading-state"},result.editorial?chip(result.editorial.state==="proposal"?
          "Propuesta documental":"Expediente documental","warning"):null,
          completion&&!compact?chip(readingStates[completion.state]):null,
        result.draft?chip(label(result.draft.scope)):null,
          Object.values(fields).some(field=>field.status==="blocked")?chip("Cotejo bloqueado","warning"):null),
        rules("Datos principales",category==="subclass"?["level"]:summaryFields[category]||
          (categoryTabs[category]===creatureTabs?summaryFields.creature:["level","parent","rarity","cost","weight"])),
        category==="subclass"&&fields.subclass_levels?recoveredSubclass("progression"):null,
        localizedDescription(fields,true),
        !(fields.description_es||fields.description_en)&&!Object.keys(fields).length?
          empty("La ficha aún no tiene datos estructurados de consulta."):null,
      ];
    }
    if(key==="sources")return sourceSection();
    if(key==="history"&&result.work)return [editHistory(result,reference,edition),proposalRecovery(result,reference,edition)];
    if(key==="history")return [
      result.historical_version?sheetLink(reference,"Abrir versión de trabajo",{tab:"history"},"button"):
        result.draft?lifecycle(result,reference):null,
      result.findings?.length?notice(result.findings.join(" · ")):null,
      !result.draft?variantList(result):null,
    ];
    if(key==="translations"){
      const es=fields.description_es,en=fields.description_en;
      const documents=result.data.fields.studio_profile?.translations||{};
      return [
        result.stale_translations?.length?notice("Hay traducciones vinculadas a una versión anterior."):null,
        localeOptions(),
        h("div",{class:"translation-columns"},[["es",es],["en",en]].map(([lang,original])=>h("section",{class:"panel panel-body",lang},
          h("h2",{},lang==="es"?"Español":"Inglés"),
          h("p",{},result.data["name_"+lang]?contentText(result.data["name_"+lang]):"Pendiente"),
          narrative(original,lang==="es"?"Descripción en español":"Descripción en inglés")||empty("Traducción pendiente"),
          documents[lang]?.source?h("small",{class:"meta"},contentText(documents[lang].source)):null))),
      ];
    }
    if(key==="variants"&&category==="weapon"&&result.unified)
      return [rules("Arma base",["effects","properties","cost","weight"]),weaponVariants(result),relations(kinds)];
    if(key==="variants")return [extensions.variant?.(),variantList(result),rules(title,keys),relations(kinds)];
    if(category==="subclass"&&["progression","traits","resources"].includes(key)&&fields.subclass_levels)
      return [recoveredSubclass(key)];
    if(category==="creature"&&key==="movement")return [movementView(fields.speed)];
    if(category==="creature"&&key==="statistics")return [creatureAbilities(fields),rules(title,keys.filter(key=>
      !["size","creature_type","alignment","abilities"].includes(key)))];
    if(category==="creature"&&["traits","actions","bonus","reactions","special"].includes(key)){
      const entries=keys.map(field=>creatureActions(fields[field])).filter(Boolean);
      return entries.length?[h("section",{class:"stat-section"},h("h2",{},title),entries)]:[];
    }
    if(category==="creature"&&key==="inventory")return [workLinks("equipment"),relations(kinds)];
    if(key==="progression"&&fields.progression){
      const item=fields.progression;
      if(result.unified)return [relations(kinds,rows=>[unifiedProgression(item,rows,category,related,false,compact)])];
      return [table(["Nivel","Competencia","Rasgos","Recursos"],item.value.map(row=>
        [row.level,row.proficiency,row.features,row.resources]),"Progresión por nivel")];
    }
    if(key==="resources"&&result.unified&&fields.progression)return [unifiedProgression(fields.progression,[],category,related,true,compact)];
    if(key==="table"&&fields.table_rows&&fields.table_columns)return [table(fields.table_columns.value,
      fields.table_rows.value.map(row=>row.map(cell=>typeof cell==="object"?null:cell)),"Tabla de la ficha")];
    return [rules(title,keys),key==="spells"||key==="access"?relations(kinds,spellList):relations(kinds),
      key==="relations"?workLinks():key==="spells"||key==="access"?workLinks("spell_access"):null];
  }

  function activate(key,record){
    if(record&&key!==selected){
      readingScroll.set(location.hash,window.scrollY);
      const next=new URLSearchParams(location.hash.split("?")[1]||"");
      next.set("tab",key);
      history.pushState(null,"","#ficha?"+next);
      ui.route=location.hash;
    }
    selected=key;
    closeDetail(false);
    for(const button of rail.querySelectorAll("button")){
      const active=button.dataset.tab===key;
      button.setAttribute("aria-selected",String(active));
      button.tabIndex=active?0:-1;
    }
    pane.setAttribute("aria-labelledby","reading-"+key);
    const items=content(key).flat(Infinity).filter(Boolean);
    const edit=extensions.edit&&editModule[key]?sheetLink(reference,"Editar sección",
      {edition,mode:"edit",tab:key},"text-button"):null;
    pane.replaceChildren(...[
      edit&&h("div",{class:"reading-actions"},edit),
      ...items,
      !items.length&&empty("Esta sección está pendiente de completar o cotejar."),
    ].filter(Boolean));
    if(record)window.scrollTo(0,readingScroll.get(location.hash)||0);
  }
  for(const key of tabs)rail.append(h("button",{type:"button",role:"tab",id:"reading-"+key,"aria-controls":"reading-panel",
    "data-tab":key,onclick:()=>activate(key,true)},category==="creature"&&key==="movement"?"Movimiento":sheetModules[key][0]));
  keyboardTabs(rail,key=>activate(key,true));
  activate(selected,false);
  if(readingScroll.has(location.hash))requestAnimationFrame(()=>{
    if(shell.isConnected)window.scrollTo(0,readingScroll.get(location.hash)||0);
  });
  return shell;
}
