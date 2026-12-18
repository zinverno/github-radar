import { createElement as h, Fragment } from "react";
import type { Edition } from "./edition";

// Each icon uses a 24 x 20 canvas. The last layer carries the short reaction.
const oddArt = [
  [
    ["#ffb252","M4 2h16v1h1v12h1v1h2v2h-2v1H2v-1H0v-2h2v-1h1V3h1z"],
    ["#ffe1a4","M4 2h16v1H4zM0 16h24v1H0zM3 3h1v12H3z"],
    ["#19232c","M5 4h14v10H5zM10 16h4v1h-4z"],
    ["#ff88a4","M6 10h2v1H6zM16 10h2v1h-2z"],
    ["#fff7dd","M7 6h1v1h1v1h1v1H9v1H8v1H7V9h1V8H7zM16 6h1v2h-1v1h1v2h-1v-1h-1V9h-1V8h1V7h1z"],
    ["#fff7dd","M11 10h2v1h1v2h-4v-2h1z"]
  ],
  [
    ["#8b9bba","M11 8V5h2v3zM11 5H7V4h4zM7 4H5V2h2zM7 1h9v1H7zM16 1h3v2h-3z"],
    ["#80e6d3","M5 7h14v1h2v2h1v3h1v5h-1v1h-4v-1h-1v-2H7v2H6v1H2v-1H1v-5h1v-3h1V8h2z"],
    ["#cefce9","M5 7h14v1H5zM3 8h2v1H3zM19 8h2v1h-2z"],
    ["#15222d","M6 9h2v2h2v2H8v2H6v-2H4v-2h2zM11 14h2v1h-2z"],
    ["#ffb252","M15 12h2v2h-2zM17 10h2v2h-2z"],
    ["#ff91c9","M18 1h3v1h2v2h-2v1h-3zM18 12h2v2h-2z"]
  ],
  [ // A tiny terminal and a rising upvote.
    ["#c6a9ff","M2 3h16v1h2v1h1v12h-2v1H2v-1H1V4h1z"],
    ["#ebdfff","M2 3h16v1H2zM1 4h1v12H1z"],
    ["#251e36","M3 7h16v9H3z"],
    ["#614a88","M3 4h1v2H3zM6 4h1v2H6zM9 4h1v2H9z"],
    ["#f1e7ff","M5 9h2v1h1v1h1v1H8v1H7v1H5v-1h1v-1h1v-1H6v-1H5z"],
    ["#c6a9ff","M10 13h4v1h-4z"],
    ["#c3fb62","M18 1h2v2h1v1h1v1h1v1h1v2h-3v4h-4V8h-3V6h1V5h1V4h1V3h1z"]
  ],
  [ // Guppy. Tail, fins, eye and two bubbles.
    ["#ffa75d","M0 5h2v1h2v1h1v1h2v6H5v1H4v1H2v1H0v-4h1V9H0z"],
    ["#ffd390","M1 7h1v1h2v1H1zM1 13h3v1H2v1H1zM2 10h3v2H2z"],
    ["#568df8","M8 3h5v1h2v3H9V5H8zM9 15h5v3h-2v1h-2v-2H9z"],
    ["#8cc6ff","M9 5h7v1h2v1h1v2h1v4h-1v1h-1v1h-2v1H9v-1H7v-1H6v-1H5V9h1V8h1V7h1V6h1z"],
    ["#e6f4ff","M11 13h5v-1h3v2h-1v1h-2v1h-6v-1H8v-1h3zM10 6h4v1h-4z"],
    ["#567ce3","M8 10h4v1h1v1h-2v1H9v-1H8z"],
    ["#152534","M15 8h2v3h-2zM18 12h2v1h-2z"],
    ["#ff976b","M13 11h2v1h-2z"],
    ["#aee7ff","M20 6h2v2h-2z"],
    ["#d0f4ff","M21 1h3v3h-3z"]
  ],
  [ // A desktop DJ with a two-deck mixer.
    ["#f999cb","M4 1h1v1h1v1h1v1h1v1h8V4h1V3h1V2h1V1h1v11h-1v1h-2v1H7v-1H5v-1H4z"],
    ["#ffd2e7","M5 6V3h1v1h1v1h1v1zM16 6V5h1V4h1V3h1v3zM9 10h6v3H9z"],
    ["#271d32","M7 8h3v1H7zM14 8h3v1h-3zM11 10h2v1h-2z"],
    ["#bf9bff","M8 1h8v1h2v1h-2v1h-1V3H9v1H8V3H6V2h2zM3 5h1v2H3zM20 5h1v2h-1z"],
    ["#8371dc","M2 7h3v5H2V7zM19 7h3v5h-3z"],
    ["#d6b7ff","M2 7h1v4H2zM21 7h1v4h-1zM6 14h12v1H6z"],
    ["#63738b","M1 14h22v5H1z"],
    ["#b6c1dc","M0 14h24v4H0z"],
    ["#211a2d","M4 14h4v1h2v2H8v1H4v-1H2v-2h2zM16 14h4v1h2v2h-2v1h-4v-1h-2v-2h2z"],
    ["#ff96c6","M5 15h2v2H5zM17 15h2v2h-2zM10 15h1v2h-1zM12 15h1v1h-1z"],
    ["#301630","M10 11h1v1h-1zM13 11h1v1h-1zM4 10h3v1H4zM5 12h2v1H5zM17 10h3v1h-3zM17 12h2v1h-2z"],
    ["#ffcff0","M6 12h3v1h1v2H5v-2h1z"],
    ["#ffcff0","M15 12h3v1h1v2h-5v-2h1z"]
  ],
] as const;
const oddHref=(name:string)=>"https://github.com/"+name;
function findIcon(i:number) {
  return h("svg",{viewBox:"0 0 24 20",className:"yr-trinket",shapeRendering:"crispEdges","aria-hidden":true},
    ...oddArt[i]!.map(([fill,d],j)=>h("path",{key:j,fill,d})));
}
type OddProps = {finds: Edition["finds"]; ru:boolean; option:number; setOption:(n:number)=>void; report:boolean};
export function Oddities({finds,ru,option,setOption,report}:OddProps) {
  const t=(r:string,e:string)=>ru?r:e;
  const n=(v:number)=>v.toLocaleString(ru?"ru":"en");
  const lang=ru?"ru":"en";
  const item=finds[option]!;
  const rank=(entry:typeof item)=>[
    entry.a?t("Топ №","Top #")+n(entry.a):null,
    entry.b?"Radar #"+n(entry.b):null
  ].filter(Boolean).join(" · ");
  const group=t("Пять странных находок","Five odd finds");
  const label=h("div",{className:"w26-label"},h("span",{"aria-hidden":true}),group);
  const links=(entry:typeof item)=>h("a",{href:oddHref(entry.name),className:"w26-text yr-source"},entry.name," ↗");
  const list=h("div",{className:"yr-finds",role:"group","aria-label":group},...finds.map((entry,i)=>{
    const name=entry.name.split("/")[1], stars=n(entry.stars)+" ★", summary=entry[lang][1];
    const card=h("span",{className:"yr-finding"},
      findIcon(i),
      h("span",{className:"yr-blurb"},
        h("span",{className:"yr-project"},h("b",null,name),h("span",null,stars)),
        h("span",null,summary)));
    return report?h("div",{key:entry.name,className:"yr-static-find"},card,
      h("p",null,entry[lang][2]),links(entry),h("small",null,rank(entry))):
      h("button",{key:entry.name,type:"button",title:entry.name,"aria-label":[name,stars,summary].join(" · "),
        "aria-pressed":i===option,"data-opt":i,onClick:()=>setOption(i)},card);
  }));
  if(report) return h(Fragment,null,
    h("div",{className:"yr-copy"},label,h("h2",null,t("Такое тоже есть на GitHub","Only on GitHub")),
      h("p",null,t("Пять проектов из каталога. Звёзды и места в списках на 16 декабря.","Five catalog projects. Stars and ranks as of December 16."))),
    h("div",{className:"yr-vis"},list));
  const line=[t("Ай!","Ouch!"),"DNS → DOOM","upvote eax",t("В еде!","Food!"),t("Тыц-тыц!","Untz untz!")][option]!;
  return h(Fragment,null,
    h("div",{className:"yr-vis yr-find-picker"},list,
      h("small",{className:"yr-note"},t("Выбери проект. Звёзды на 16 декабря.","Pick a project. Stars as of December 16."))),
    h("div",{className:"yr-copy yr-feature"},label,
      h("div",{className:"yr-quip yr-quip-"+option,key:option,"aria-hidden":true},
        findIcon(option),h("span",null,line)),
      h("div",{className:"yr-tale","aria-live":"polite","aria-atomic":true},
        h("h2",null,item[lang][0]),h("p",null,item[lang][2])),
      h("div",{className:"yr-sourceline"},links(item),
        h("span",{className:"yr-mobile-stars"},n(item.stars)+" ★"),h("small",null,rank(item)))));
}
