"use strict";

const unifiedLabels={
  level:"Nivel",hit_die:"Dado de golpe",starting_hp:"Puntos de golpe iniciales",later_hp:"Puntos de golpe a niveles superiores",
  armor_training:"Armaduras",weapon_training:"Armas",tool_training:"Herramientas",saving_throw_training:"Salvaciones",
  skill_training:"Habilidades",proficiencies:"Competencias",saving_throws:"Tiradas de salvación",starting_equipment:"Equipo inicial",
  equipment_choices:"Elecciones de equipo",proficiency_choices:"Elecciones de competencias",multiclass:"Multiclase",
  caster:"Lanzamiento de conjuros",school:"Escuela de magia",ritual:"Ritual",concentration:"Concentración",
  size:"Tamaño",creature_type:"Tipo de criatura",speed:"Velocidad",languages:"Idiomas",senses:"Sentidos",
  ability_bonuses:"Bonificadores de característica",armor_class:"Clase de Armadura",hit_points:"Puntos de golpe",
  hit_dice:"Dados de golpe",abilities:"Características",challenge:"Desafío",xp:"Experiencia",skills:"Habilidades",
  resistances:"Resistencias",immunities:"Inmunidades",vulnerabilities:"Vulnerabilidades",conditions:"Estados",
  weapon_category:"Categoría del arma",weapon_kind:"Tipo de arma",properties:"Propiedades",effects:"Daño y efectos",
  weight:"Peso",cost:"Precio",base_ac:"CA base",ac_bonus:"Bonificador de escudo",dexterity:"Destreza",
  dexterity_limit:"Límite de Destreza",strength:"Fuerza requerida",stealth_disadvantage:"Desventaja en Sigilo",
  armor_category:"Categoría de armadura",range_normal:"Alcance normal",range_max:"Alcance máximo",
  casting_time:"Tiempo de lanzamiento",range:"Alcance",components:"Componentes",duration:"Duración",
  material_text:"Materiales",higher_levels:"A niveles superiores",spell_saves:"Tirada de salvación",
  area:"Área",area_shape:"Forma del área",area_size:"Dimensión del área",target_count:"Número de objetivos",
  attack_bonus:"Bonificador al ataque",damage_bonus:"Bonificador al daño",magic_ac_bonus:"Bonificador mágico de CA",
  rarity:"Rareza",attunement:"Sintonización",attuned:"Sintonización",attunement_detail:"Detalle de sintonización",
  progression:"Progresión",features:"Rasgos",traits:"Rasgos",trait_text:"Atributos de la publicación",
  benefits:"Beneficios",requirements:"Requisitos",parent:"Entidad principal",actions:"Acciones",
  bonus_actions:"Acciones adicionales",reactions:"Reacciones",legendary_actions:"Acciones legendarias",lair:"Guarida",
  regional_effects:"Efectos regionales",description_es:"Descripción en español",description_en:"Descripción en inglés",
  name_es:"Nombre en español",name_en:"Nombre en inglés",cast:"Lanzamiento",damage_scaling:"Escalado de daño",
  healing_scaling:"Escalado de curación",features_or_text:"Descripción o rasgos",proficiency_bonus:"Competencia",
  gear_category:"Categoría de equipo",application:"Aplicación",table_rows:"Filas de tabla",
  tools:"Herramientas",spellcasting:"Lanzamiento de conjuros",resources:"Recursos",alignment:"Alineamiento",
  capacity:"Capacidad de carga",cargo_capacity:"Carga",crew:"Tripulación",passengers:"Pasajeros",
  charges:"Cargas",prerequisites:"Prerrequisitos",proficiency:"Competencia",speed_text:"Velocidad",
  language_choices:"Elecciones de idioma",feature_specific:"Detalles del rasgo",
  personality:"Rasgos de personalidad",ideals:"Ideales",bonds:"Vínculos",flaws:"Defectos",
};
const relationNames={
  equipment_category:"Categorías de equipo",property:"Propiedades del arma",proficiency:"Competencias",
  saving_throw:"Tiradas de salvación",equipment:"Equipo",subclass:"Subclases",class:"Clase",
  class_feature:"Rasgos de clase",racial_trait:"Rasgos raciales",racial_option:"Opciones raciales",subrace:"Subrazas",
  spell_access:"Acceso a conjuros",requires:"Requisitos",language:"Idiomas",other:"Otras referencias",
  variant:"Variantes",progression:"Progresiones",school:"Escuelas de magia",damage_type:"Tipos de daño",
};
const resourceNames={
  action_surges:"Acción súbita",arcane_recovery_levels:"Recuperación arcana",aura_range:"Alcance del aura",
  bardic_inspiration_die:"Inspiración bárdica",brutal_critical_dice:"Dados de crítico brutal",
  channel_divinity_charges:"Canalizar divinidad",destroy_undead_cr:"Destruir muertos vivientes",
  extra_attacks:"Ataques adicionales",favored_enemies:"Enemigos predilectos",favored_terrain:"Terrenos predilectos",
  indomitable_uses:"Indomable",infused_items:"Objetos imbuidos",infusions_known:"Infusiones conocidas",
  invocations_known:"Invocaciones conocidas",ki_points:"Puntos de ki",martial_arts:"Dado de artes marciales",
  metamagic_known:"Metamagias conocidas",rage_count:"Furias",rage_damage_bonus:"Daño de furia",
  sneak_attack:"Ataque furtivo",song_of_rest_die:"Canción de descanso",sorcery_points:"Puntos de hechicería",
  unarmored_movement:"Movimiento sin armadura",wild_shape_fly:"Forma salvaje con vuelo",
  wild_shape_max_cr:"Desafío de forma salvaje",wild_shape_swim:"Forma salvaje con nado",
  creating_spell_slots:"Conversión de espacios",magical_secrets_max_5:"Secretos mágicos (grado 5)",
  magical_secrets_max_7:"Secretos mágicos (grado 7)",magical_secrets_max_9:"Secretos mágicos (grado 9)",
  mystic_arcanum_level_6:"Arcanum de grado 6",mystic_arcanum_level_7:"Arcanum de grado 7",
  mystic_arcanum_level_8:"Arcanum de grado 8",mystic_arcanum_level_9:"Arcanum de grado 9",
};
const sourceNames={bits:"5e Bits",magical20:"Magical20",open5e:"Open5e","open5e-data":"Datos de Open5e",
  "srd-en":"SRD en inglés","srd-es":"DRS en español","5thsrd":"Índice 5thSRD",dndb:"Índice de D&D Beyond",
  "foundry-331":"Foundry 3.3.1", "bits-archive":"Archivo de 5e Bits"};
const editionName=key=>{
  if(key==="2014-core")return "Reglas básicas de 2014";
  if(key==="srd2014")return "SRD 5.1 · 2014";
  if(key.includes(":history:"))return (sourceNames[key.split(":")[0]]||book(key.split(":")[0]))+" · histórica";
  if(key.includes(":document:"))return book(key.split(":")[0])+" · revisión documental";
  return sourceNames[key]||book(key);
};
const sourceName=row=>row.title||sourceNames[row.source_id]||book(row.source_id);
const equipmentCategories={weapon:"Armas",armor:"Armaduras","martial-weapons":"Armas marciales",
  "melee-weapons":"Armas cuerpo a cuerpo","martial-melee-weapons":"Armas marciales cuerpo a cuerpo",
  "simple-weapons":"Armas sencillas","ranged-weapons":"Armas a distancia","light-armor":"Armaduras ligeras",
  "medium-armor":"Armaduras medias","heavy-armor":"Armaduras pesadas","shields":"Escudos"};
const readingStates={available:"Disponible",proposal:"Propuesta documental",blocked:"Cotejo bloqueado",
  recovered:"Recuperado de una versión histórica",complete:"Núcleo medido completo",partial:"Perfil parcial",
  description:"Descripción disponible",name_or_reference:"Nombre o referencia"};
const bodyList=children=>h("ul",{class:"unified-list"},children.map(child=>h("li",{},child)));

function displayRule(value,key="") {
  if(value===undefined||value===null||value==="")return "Pendiente";
  if(typeof value==="boolean")return value?"Sí":"No";
  if(typeof value==="number")return key==="hit_die"?"d"+value:fmt.format(value);
  if(typeof value==="string"){
    const choices={school:vocab("schools"),weapon_category:weaponChoices,weapon_kind:weaponKinds,armor_category:armorChoices,
      rarity:{common:"Común",uncommon:"Infrecuente",rare:"Raro","very-rare":"Muy raro",legendary:"Legendario"},
      caster:{NONE:"Sin lanzamiento",FULL:"Completo",HALF:"Medio",PACT:"Magia de pacto"}};
    return choices[key]?.[value]||value;
  }
  if(Array.isArray(value)){
    if(key==="properties")return binding(()=>value.map(item=>tr(vocab("properties")[item]||item)).join(", "));
    if(["hit_dice","terms","starting_hp","later_hp"].includes(key)&&value.every(row=>row.kind))return localizedFormula(value);
    if(key==="effects")return damageSummary(value)||binding(()=>value.map(row=>tr(vocab("effects")[row.kind]||"Efecto")).join(", "));
    if(key==="components"&&value.every(item=>typeof item==="string"))return value.join(", ");
    return bodyList(value.map(item=>displayRule(item,key)));
  }
  if(value.unlimited===true)return "Ilimitado";
  if(Number.isFinite(value.amount)&&value.unit)
    return measureText(value,{...vocab("currencies"),...vocab("units")})||fmt.format(value.amount)+" "+value.unit;
  if(value.dice_count&&value.dice_value)return value.dice_count+"d"+value.dice_value;
  if(value.index&&value.name)return value.name;
  if(value.name&&typeof value.name==="string"){
    const description=value.desc||value.text;
    return h("div",{},h("strong",{},value.name),description&&h("p",{},Array.isArray(description)?description.join(" "):description));
  }
  if(value.equipment&&value.quantity!==undefined)return h("span",{},String(value.quantity)+" × ",displayRule(value.equipment));
  if(key==="description_es"||key==="description_en")return "";
  const known={walk:"Caminar",fly:"Volar",climb:"Trepar",swim:"Nadar",burrow:"Excavar",hover:"Planeo",
    desc:"Descripción",choose:"Elecciones",type:"Tipo",prerequisites:"Prerrequisitos",minimum_score:"Mínimo",
    ability_score:"Característica",proficiencies:"Competencias",dc_type:"Característica de salvación",
    dc_success:"Con éxito",success_type:"Con éxito",size:"Dimensión",value:"Valor",skill:"Habilidad",
    proficiency:"Competencia",from:"Opciones",options:"Opciones",item:"Opción",of:"Opción",count:"Cantidad",
    score:"Puntuación",modifier:"Modificador",...vocab("abilities"),...resourceNames};
  const entries=Object.entries(value).filter(([field])=>known[field]||unifiedLabels[field]||/^\d+$/.test(field));
  return entries.length?h("dl",{class:"rule-details"},entries.map(([field,body])=>h("div",{},h("dt",{},
    known[field]||unifiedLabels[field]||"Nivel "+field),h("dd",{},displayRule(body,field))))):"Detalle disponible en la fuente";
}

function sourceLink(mark,title) {
  if(mark.candidate_id&&mark.revision){
    return link("expediente",title,{id:mark.candidate_id,revision:mark.revision},"text-button");
  }
  if(mark.page&&mark.revision&&ui.info.books[mark.source_id]){
    const box=mark.locators?.[0]?.bbox;
    return link("fuente",title,{revision:mark.revision,source:mark.source_id,physical:mark.page,
      printed:mark.printed,bbox:box?.join(",")},"text-button");
  }
  if(mark.version_id)return h("span",{},title);
  return h("span",{},title);
}

function sourcesFor(sources) {
  const seen=new Set();
  return sources.flatMap(source=>{
    const key=[source.source_id,source.page,source.version_id,source.candidate_id].join("/");
    if(seen.has(key))return [];
    seen.add(key);
    return [sourceLink(source,sourceName(source)+(source.printed?" · p. "+source.printed:source.page?" · física "+source.page:""))];
  });
}

function provenanceDetails(item) {
  const labelText=readingStates[item.status]||"Disponible";
  return h("details",{class:"field-source"},h("summary",{},item.conflict?"Fuentes · diferencia por revisar":"Fuentes · "+labelText),
    bodyList(sourcesFor(item.sources)),...item.alternatives.map(option=>h("div",{class:"alternative-field"},
      h("p",{},"Otro valor documentado"),displayRule(option.value),bodyList(sourcesFor(option.sources)))));
}

function fieldGroup(fields,title,keys,compact=false) {
  const rows=keys.filter(key=>Object.hasOwn(fields,key));
  if(!rows.length)return null;
  return h("section",{class:"unified-section"},h("h2",{},title),h("dl",{class:"unified-facts"},
    rows.map(key=>h("div",{},h("dt",{},unifiedLabels[key]||key),h("dd",{},fields[key].literals?
      localContent(fields[key].literals.es||fields[key].value,fields[key].literals.en||fields[key].value):
      displayRule(fields[key].value,key)),
      !compact&&fields[key].sources.length?provenanceDetails(fields[key]):null))));
}

function unifiedProgression(item,relations,category,related=sheetLink,resourcesOnly=false,compact=false) {
  const rows=item.value, featureNames=new Map(relations.filter(row=>row.kind==="class_feature")
    .map(row=>[row.other,row.name]));
  const counters=Object.keys(resourceNames).filter(key=>rows.some(row=>Object.hasOwn(row.resources_detail||{},key)));
  const hasCantrips=rows.some(row=>row.cantrips!=null);
  const hasSpells=rows.some(row=>row.spells!=null);
  const hasSlots=rows.some(row=>row.slots?.length);
  const levelMap=new Map(rows.map(row=>[row.level,row]));
  const headings=["Nivel",...(!resourcesOnly?["Competencia","Rasgos y mejoras"]:[]),...(hasCantrips?["Trucos"]:[]),
    ...(hasSpells?["Conjuros conocidos"]:[]),...(hasSlots?["Espacios por grado"]:[]),...counters.map(key=>resourceNames[key]),
    ...(!compact?["Fuentes"]:[])];
  const levels=category==="class"?Array.from({length:20},(_,i)=>i+1):rows.map(row=>row.level);
  const availability={unknown:"Pendiente de cotejo",absent:"Sin registro",inherited:"Según el nivel del personaje",
    not_applicable:"No aplica",conflict:"Valores en conflicto"};
  const body=levels.map(level=>{
    const row=levelMap.get(level);
    if(!row)return [level,...headings.slice(1).map((_,i)=>i===0?"Sin registro":null)];
    const names=(row.feature_entries||[]).map(feature=>{
      if(typeof feature==="string")return feature;
      const id="class_feature:"+feature.index;
      return featureNames.has(id)?related("canonical:"+id,featureNames.get(id)||feature.name):feature.name;
    });
    const modifiers=counters.map(key=>row.resources_detail?.[key]===undefined?null:displayRule(row.resources_detail[key],key));
    const text=row.features||row.printed_features;
    const features=names.length&&!text?bodyList(names):text?h("div",{},text,
      names.length?h("details",{},h("summary",{},"Rasgos enlazados"),bodyList(names)):null):null;
    const proficiency=(row.proficiency_state==="observed"||!row.proficiency_state)&&row.proficiency!=null?signed(row.proficiency):
      availability[row.proficiency_state]||null;
    const levelsOfMagic=row.slots||[];
    const availableSlots=levelsOfMagic.filter(slot=>slot.count>0);
    const byTier=new Map(levelsOfMagic.map(slot=>[slot.tier,slot.count]));
    const slots=hasSlots?h("div",{},availableSlots.map(slot=>slot.tier+"º × "+slot.count).join(" · ")||
      (levelsOfMagic.length?"Sin espacios":"Sin registro"),
      h("details",{},h("summary",{},"Por grado"),bodyList(Object.entries(row.slot_states||{}).map(([tier,state])=>
        tier+"º · "+(state==="observed"?byTier.get(Number(tier)):availability[state]))))):null;
    return [level,...(!resourcesOnly?[proficiency,features]:[]),
      ...(hasCantrips?[row.cantrips]:[]),...(hasSpells?[row.spells]:[]),
      ...(hasSlots?[slots]:[]),
      ...modifiers,...(!compact?[h("details",{},h("summary",{},"Origen"),bodyList(sourcesFor(row.sources||[])))]:[])];
  });
  const title=resourcesOnly?"Recursos por nivel":"Progresión por nivel";
  return h("section",{class:"unified-section"},h("h2",{},title),table(headings,body,title),compact?null:provenanceDetails(item));
}

function unifiedLinks(profile,related=sheetLink) {
  const byKind=new Map();
  for(const row of profile.relations){
    if(!row.name||!relationNames[row.kind])continue;
    const kind=row.kind==="subclass"&&profile.category==="subclass"?"class":row.kind;
    if(!byKind.has(kind))byKind.set(kind,[]);
    byKind.get(kind).push(row);
  }
  const priority=["proficiency","saving_throw","class","class_feature","subclass","racial_trait","racial_option",
    "subrace","equipment","equipment_category","property","spell_access","requires","language","variant","progression",
    "school","damage_type","other"];
  return priority.filter(key=>byKind.has(key)).map(key=>{
    const rows=byKind.get(key);
    const display=rows.map(row=>{
      const role=row.context==="multiclass"?"Multiclase":row.context.startsWith("proficiency_choices")?"Elección":
        row.context.startsWith("starting_equipment_options")?"Equipo opcional":
          row.kind==="spell_access"&&row.context==="list"?"Lista de clase":null;
      const note=[row.level?"Nivel "+row.level:null,role,row.language==="en"?"Inglés":null].filter(Boolean).join(" · ");
      const key=row.other.split(":").at(-1);
      const translated=row.kind==="equipment_category"?equipmentCategories[key]:
        row.kind==="property"?vocab("properties")[key.replaceAll("-","_")]:null;
      return h("li",{},h("div",{class:"relationship-label"},related("canonical:"+row.other,
        localizedName(translated||row.name_es,row.name_en,row.name)),
        note?h("small",{class:"meta"},note):null),h("details",{},h("summary",{},"Fuentes"),bodyList(sourcesFor(row.sources))));
    });
    const list=h("ul",{class:"unified-relations"},display);
    if(rows.length<=12||["class_feature","subclass","racial_trait","racial_option"].includes(key))
      return h("section",{class:"unified-section"},h("h2",{},relationNames[key]),list);
    return h("details",{class:"unified-section"},h("summary",{},relationNames[key]+" ("+count(rows.length)+")"),list);
  });
}

function variantList(result) {
  const variants=(result.configurations||[]).map(row=>h("li",{},sheetLink(row.id,localizedName(row.name,row.name_en)),
    smaller({published_configuration:"Configuración publicada",derived_rule:"Configuración derivada",documentary_configuration:"Propuesta documental"}[row.kind])));
  const personal=[...(result.drafts||[]),...(result.documentary_drafts||[])].map(row=>
    h("li",{},sheetLink("draft:"+row.id,row.name),smaller(label(row.scope))));
  return variants.length||personal.length?panel("Variantes y trabajo local",null,h("div",{class:"panel-body"},
    variants.length?h("ul",{class:"unified-list"},variants):null,personal.length?h("ul",{class:"unified-list"},personal):null)):null;
}

function variantComparison(result,onRestore=null) {
  const option=result.configuration;
  const side=option?h("p",{class:"meta"},"Procedencia · "+option.sources.map(sourceName).join(", ")):null;
  const description=option?.description?.length?h("section",{class:"sheet-prose"},
    h("h2",{},option.lang==="es"?"Descripción de la configuración":"Descripción de la configuración · inglés"),
    option.description.map(line=>h("p",{},line))):null;
  const labels={added:"Añadido",changed:"Modificado",removed:"Retirado",inherited:"Heredado"};
  const rows=(result.changes||[]).filter(row=>unifiedLabels[row.field]).map(row=>
    [unifiedLabels[row.field],row.field==="cost"&&option&&row.kind==="removed"?"Precio de la variante sin cotejar":labels[row.kind],
      displayRule(row.base,row.field),displayRule(row.value,row.field),
      ...(onRestore?[row.kind==="inherited"?null:act("Volver a heredar",()=>onRestore(row.field))]:[])]);
  return panel("Comparación con la entidad base",null,h("div",{class:"panel-body stack"},
    sheetLink(result.base_ref,"Abrir entidad base",{},"button"),side,
    option?.rarity?h("p",{},"Rareza · ",displayRule(option.rarity,"rarity")):null,description,
    table(["Campo","Cambio","Base","Variante",...(onRestore?[""]:[])],rows)));
}

async function sourcePage(container,params) {
  const physical=Number(params.get("physical"));
  const source=params.get("source");
  const bbox=params.get("bbox")?.split(",").map(Number);
  if(!Number.isInteger(physical)||!ui.info.books[source])throw new Error("Selecciona una página del ejemplar local.");
  const record={physical,source_id:source,revision_id:params.get("revision")||ui.revision,
    printed:params.get("printed"),bbox:bbox?.length===4&&bbox.every(Number.isFinite)?bbox:null};
  const panel=viewer(record);
  container.append(heading(book(source),"Página "+(record.printed||physical)),panel.element);
  await panel.show();
}
