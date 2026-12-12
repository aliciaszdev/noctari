"use strict";

const movementNames={walk:"Caminar",fly:"Volar",swim:"Nadar",climb:"Trepar",burrow:"Excavar"};
const creatureTypeNames={aberration:"Aberración",beast:"Bestia",celestial:"Celestial",construct:"Autómata",
  dragon:"Dragón",elemental:"Elemental",fey:"Feérico",fiend:"Infernal",giant:"Gigante",humanoid:"Humanoide",
  monstrosity:"Monstruosidad",ooze:"Cieno",plant:"Planta",undead:"Muerto viviente"};

function taxonomyName(category,value) {
  if(typeof value!=="string")return null;
  const record=ruleChoices(category);
  const key=value.includes(":")?value:category+":"+value.toLowerCase().replaceAll(" ","-");
  const typed=category==="creature_type"?creatureTypeNames[key.split(":").at(-1).replace(/^srd-/,"")]:null;
  return typed||record[key]||value.charAt(0).toUpperCase()+value.slice(1);
}

function creatureType(fields) {
  return [
    taxonomyName("size",fields.size?.value),taxonomyName("creature_type",fields.creature_type?.value),
    taxonomyName("alignment",fields.alignment?.value),
  ].filter(Boolean).flatMap((piece,index)=>index?[" · ",piece]:[piece]);
}

function keyFacts(items,cls="") {
  return h("dl",{class:"key-facts "+cls},items.map(([name,value])=>
    h("div",{},h("dt",{},name),h("dd",{},value??h("span",{class:"meta"},"—")))));
}

function creatureAbilities(fields) {
  const abilities=fields.abilities?.value||{};
  if(!Object.keys(abilities).length)return empty("Puntuaciones de característica pendientes.");
  return keyFacts(Object.entries(vocab("abilities")).map(([id,title])=>{
    const observed=abilities[id]||{};
    const modifier=observed.modifier??(Number.isFinite(observed.score)?Math.floor((observed.score-10)/2):null);
    return [title,observed.score==null?null:h("span",{class:"ability-value"},observed.score,
      modifier!=null?h("small",{class:"meta"},"("+signed(modifier)+")"):null)];
  }),"ability-facts");
}

function movementView(field) {
  const speed=field?.value;
  if(!speed)return empty("Movimiento pendiente.");
  if(typeof speed==="string")return h("p",{},speed);
  return keyFacts(Object.entries(movementNames).flatMap(([key,title])=>{
    const value=speed[key];
    if(value==null)return [];
    const text=displayRule(value);
    return [[title,h("span",{},text,value.condition?h("small",{class:"meta"}," · "+value.condition):null)]];
  }),"movement-facts");
}

function creatureActions(field) {
  const rows=field?.value;
  if(!Array.isArray(rows)||!rows.length)return null;
  const source=field.sources.find(mark=>["es","en"].includes(mark.language))?.language||field.original_language;
  return h("div",{class:"feature-list"},rows.filter(row=>row?.name).map(row=>{
    const modifiers=[row.attack_bonus!=null?localeMessage("Ataque "+signed(row.attack_bonus),"Attack "+signed(row.attack_bonus)):null,
      row.reach?contentText(row.reach):null,row.targets?contentText(row.targets):null].filter(Boolean);
    const printed=row.text||(Array.isArray(row.desc)?row.desc.join("\n\n"):row.desc)||"";
    const es=row.text_es||(source!=="en"?printed:null),en=row.text_en||(source!=="es"?printed:null);
    return h("article",{class:"feature-entry"},h("h3",{},localizedName(row.name_es||(source==="es"?row.name:null),
      row.name_en||(source==="en"?row.name:null),row.name)),
      modifiers.length?h("p",{class:"meta"},modifiers.flatMap((item,index)=>index?[" · ",item]:[item])):null,
      h("p",{},localContent(es,en)),
      source&&es&&!en?h("small",{class:"meta translation-pending preferred-en"},"Traducción pendiente"):null,
      source&&en&&!es?h("small",{class:"meta translation-pending preferred-es"},"Traducción pendiente"):null,
      row.effects?.length?h("p",{class:"feature-damage"},damageSummary(row.effects)||null):null);
  }));
}

function creatureOverview(fields) {
  return [
    keyFacts([["Clase de armadura",fields.armor_class?.value],["Puntos de golpe",fields.hit_points?.value],
      ["Desafío",fields.challenge?.value==null?null:challengeText(fields.challenge.value)],
      ["Experiencia",fields.xp?.value==null?null:fmt.format(fields.xp.value)]],"primary-facts"),
    h("section",{class:"stat-section"},h("h2",{},"Características"),creatureAbilities(fields)),
    h("section",{class:"stat-section"},h("h2",{},"Movimiento"),movementView(fields.speed)),
  ];
}

function challengeText(value) {
  return {0.125:"1/8",0.25:"1/4",0.5:"1/2"}[value]??(Number.isFinite(Number(value))?fmt.format(Number(value)):value);
}

function editHistory(result,reference,edition) {
  const work=result.work;
  if(!work)return null;
  const openVersion=version=>sheetLink(reference,version?"Consultar":"Consultar original",
    {edition,tab:"history",work_version:version},"text-button");
  function compare(version){
    const body=h("div",{class:"stack"});
    let loaded=false;
    return h("details",{ontoggle:async event=>{
      if(!event.currentTarget.open||loaded)return;
      loaded=true;
      body.replaceChildren(empty("Cargando comparación…"));
      try{
        const old=await request("/api/studio/sheet",{ref:reference,revision:ui.revision,edition,work_version:version,display:"compact"});
        const latest=work.selected===null?result:await request("/api/studio/sheet",
          {ref:reference,revision:ui.revision,edition,display:"compact"});
        const before=(old.unified||privateReading(old)).fields,after=(latest.unified||privateReading(latest)).fields;
        const keys=[...new Set([...Object.keys(before),...Object.keys(after)])].filter(key=>
          unifiedLabels[key]&&JSON.stringify(before[key]?.value)!==JSON.stringify(after[key]?.value));
        body.replaceChildren(keys.length?table(["Campo","Versión consultada","Actual"],keys.map(key=>
          [unifiedLabels[key],displayRule(before[key]?.value,key),displayRule(after[key]?.value,key)]),"Cambios por campo"):
          empty("Los valores de esta versión coinciden con la ficha actual."));
      }catch(error){body.replaceChildren(notice(error.message));loaded=false;}
    }},h("summary",{},"Comparar"),body);
  }
  const restore=version=>act("Restaurar",async()=>{
    if(!await confirmChange("Restaurar esta versión","Studio guardará la restauración en el historial de esta ficha."))return;
    await request("/api/studio/effective",{},{
      ref:reference,revision:ui.revision,edition,version:work.version,restore:version,
    });
    const destination=href("ficha",{ref:reference,edition,tab:"history"});
    if(location.hash===destination)await render();else location.hash=destination;
  },"text-button");
  if(!work.history.length)return panel("Cambios guardados",null,h("div",{class:"panel-body"},
    h("p",{},"Esta ficha conserva su lectura de origen. Los cambios aparecerán aquí al guardar.")));
  const versions=work.history.map(row=>["Versión "+row.version,day(row.created),
    row.version===work.version?chip("Actual","good"):h("div",{class:"stack"},openVersion(row.version),compare(row.version)),
    row.version===work.version?null:restore(row.version)]);
  versions.push(["Original",null,h("div",{class:"stack"},openVersion(0),compare(0)),restore(0)]);
  return panel("Cambios guardados",null,h("div",{class:"panel-body stack"},
    work.selected!==null?sheetLink(reference,"Volver a la ficha actual",{edition,tab:"history"},"button"):null,
    table(["Versión","Fecha","Consulta",""],versions,"Historial de la ficha")));
}

function proposalRecovery(result,reference,edition){
  const proposals=[...(result.drafts||[]),...(result.documentary_drafts||[])].filter(item=>item.scope==="proposal");
  if(!proposals.length||result.work.selected!==null)return null;
  return panel("Propuestas anteriores",null,h("div",{class:"panel-body stack"},proposals.map(item=>{
    const body=h("div",{class:"stack"});
    const source=select("",Array.from({length:item.version},(_,index)=>{
      const version=item.version-index;
      return [version,"Versión "+version];
    }),item.version);
    const payload={ref:reference,edition,revision:ui.revision,id:item.id};
    const title=path=>{
      const key=path[1]==="studio_profile"?path[2]:path.at(-1);
      return unifiedLabels[key]||({paragraphs:"Descripción",translations:"Traducciones",level:"Nivel"})[key]||"Campo documental";
    };
    const preview=act("Comparar para recuperar",async()=>{
      const comparison=await request("/api/studio/effective/recover",{},{...payload,source_version:Number(source.value)});
      const selected=new Set();
      const recover=act("Recuperar en esta ficha",async()=>{
          if(!await confirmChange("Recuperar cambios","Studio guardará una nueva versión de trabajo."))return;
          await request("/api/studio/effective/recover",{},{...payload,source_version:comparison.source_version,
            source_latest:comparison.source_latest,version:comparison.version,paths:[...selected],apply:true});
          notify("Cambios recuperados.");
          await render();
      },"primary");
      recover.disabled=true;
      const rows=comparison.details.map(row=>[
        row.conflict?chip("Conflicto","warning"):h("input",{type:"checkbox","aria-label":title(row.path),onchange:event=>{
          if(event.target.checked)selected.add(row.path);else selected.delete(row.path);
          recover.disabled=!selected.size;
        }}),title(row.path),displayRule(row.current),displayRule(row.historical),
      ]);
      body.replaceChildren(...[
        rows.length?table(["Elegir","Campo","Actual","Propuesta anterior"],rows):empty("Los valores ya coinciden."),
        comparison.changes.length?recover:null,
      ].filter(Boolean));
    });
    source.addEventListener("change",()=>body.replaceChildren());
    return h("div",{class:"stack"},h("strong",{},item.name),
      h("div",{class:"actions"},fieldLabel("Versión de la propuesta",source),
        sheetLink("draft:"+item.id,"Consultar propuesta",{tab:"history"},"button"),preview),body);
  })));
}

function weaponVariants(result) {
  const rows=(result.configurations||[]).map(row=>[
    sheetLink(row.id,localizedName(row.name,row.name_en)),row.parameters?.bonus!=null?signed(row.parameters.bonus):null,
    row.sources?.[0]?sourceName(row.sources[0]):null,
  ]);
  for(const row of result.drafts||[]){
    if(row.scope==="variant")rows.push([sheetLink("draft:"+row.id,row.name),null,"Personal"]);
  }
  return rows.length?table(["Variante","Bonificador","Procedencia"],rows,"Variantes compatibles"):
    empty("Puedes crear una variante personal desde esta ficha.");
}
