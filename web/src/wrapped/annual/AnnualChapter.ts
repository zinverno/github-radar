import { createElement as h, Fragment, type ReactNode } from "react";
import { NumberRoll } from "../NumberRoll";
import { Signal } from "../Chapters";
import { identicon } from "../../lib/identicon";
import type { EditionAccess } from "./edition";
import { Poster } from "./Poster";
import { annual, isQuiz } from "./contents";
import { Quiz, QuizResult } from "./quiz";
import { Oddities } from "./Oddities";

const slices = ["all","a","b"] as const;
type Slice = typeof slices[number];
const codeColors:Record<string,string> = {
  Python:"#9bc4ff", TypeScript:"#76e6d8", Rust:"#ffad80", JavaScript:"#f6d46f",
  Go:"#8ed5ff","C++":"#db9df8", C:"#c1c8cc", "C#":"#ff9fc5", Swift:"#ff9666", HTML:"#e4b7f9",
};
const roleColors = ["#c2a4ff","#79e7d4","#ffb65c","#54616a"];
const fieldColors = ["#ff94cb","#ceabff","#86d4ff","#78e4d6","#b7e88b"];
const url = (group:string) => "/repositories?group="+group;
const zone = (id:string,group="all") => "/ecosystem?group="+group+"&area="+id;
const ref = (name:string) => "https://github.com/"+name;
type Props = EditionAccess & {
  index:number; ru:boolean; option:number; setOption:(n:number)=>void;
  go:(n:number)=>void; method:()=>void; report:boolean;
  choices:Readonly<Record<number,number>>; resetQuiz:()=>void;
};

export function AnnualChapter({facts,onUnavailable,index,ru,option,setOption,go,method,report,choices,resetQuiz}:Props) {
  const slug=annual[index]![0];
  if(slug==="oddities") return h(Oddities,{finds:facts.finds,ru,option,setOption,report});
  if(isQuiz(slug)) return h(Quiz,{facts,slug,ru,report,option,setOption,go});
  const { groups, areas, leaders, languages, readme } = facts;
  const t=(r:string,e:string)=>ru?r:e;
  const n=(v:number)=>String(v).replace(/\B(?=(\d{3})+(?!\d))/g, ru?"\u00a0":",");
  const dec=(v:number,places=2)=>v.toFixed(places).replace(".",ru?",":".");
  const pct=(v:number,total:number)=>dec(v*100/total)+"%";
  const label=(title:string)=>h("div",{className:"w26-label"},h("span",{"aria-hidden":true}),title);
  const title=(s:string)=>h("h2",null,s);
  const prose=(...s:ReactNode[])=>h("p",null,...s);
  const note=(...s:ReactNode[])=>h("small",{className:"yr-note"},...s);
  const big=(value:number,suffix="",decimals=0)=>h(NumberRoll,{ru,value,suffix,decimals});
  const out=(path:string,caption:string)=>h("a",{className:"w26-text",href:path},caption,h("span",{"aria-hidden":true}," ↗"));
  const actions=(...children:ReactNode[])=>h("div",{className:"w26-actions"},...children);
  const part=(...children:ReactNode[])=>h("div",{className:"yr-copy"},...children);
  const vis=(...children:ReactNode[])=>h("div",{className:"yr-vis"},...children);
  const scene=(left:ReactNode,right:ReactNode)=>h(Fragment,null,left,right);
  const tabs=(names:string[],caption:string,pick=option,shift=0)=>h("div",{className:"w26-options",role:"group","aria-label":caption},
    ...names.map((s,i)=>h("button",{key:s,"aria-pressed":i===pick,"data-opt":i+shift,onClick:()=>setOption(i+shift)},s)));
  const samples=()=>tabs([t("Все","All"),t("Топ 2026","Top 2026"),"Radar"],t("Выборка","Sample"));
  const icon=(name:string,size:number,color?:string)=>{
    const shape=identicon(name);
    return h("svg",{viewBox:"0 0 5 5",width:size,height:size,shapeRendering:"crispEdges","aria-hidden":true},
      h("path",{fill:color??shape.color,d:shape.path}));
  };
  const group:Slice=slices[option]??"all", g=groups[group];
  const cat=t("К каталогу","Open catalog");
  const fact=(i:number)=>label(t("Любопытный факт","Did you know")+" 0"+i+" / 03");
  const stars=(v:number)=>n(v)+" ★";
  if(slug==="edition"){
    return scene(
      h("div",{className:"w26-intro"},
        h("div",{className:"w26-coverline"},label(t("Год на GitHub","A year on GitHub")),
          h("button",{className:"w26-text",onClick:method},t("Как считали","Method")," ↗")),
        h("h1",null,"Wrapped ",h("em",null,"2026")),
        prose(h("strong",null,n(groups.all.total),t(" проекта. "," projects. ")),
          t("На чём их пишут, где уже тесно и сколько звёзд может собрать один промпт?","Which languages lead, where is the crowd, and how many stars can a single prompt earn?")),
        h("small",null,t("Топ 2026 и Radar · срез по 16 декабря 2026","Top 2026 and Radar · through December 16, 2026")),
        actions(h("button",{className:"w26-primary",onClick:()=>go(1)},t("Смотреть итоги","Start the story"),h("span",null,"→")),
          h("a",{href:"/wrapped/2026/personal",className:"w26-personal",title:t("Личные итоги по 12 декабря","Personal results through December 12")},
            h("span",null,t("Получить мои итоги","Get my Wrapped")),h("span",null,t("Мои итоги","My Wrapped"))))),
      h(Signal));
  }
  if(slug==="twenty"){
    const who=leaders[option]!, core=leaders.filter(v=>v.role==="primary").length;
    return scene(part(label(t("Топ 2026 · по звёздам","Top 2026 · by stars")),title(t("ИИ в первой двадцатке","AI in the top twenty")),
      big(leaders.length,t(" из 20"," of 20")),
      prose(t("У ","For "),h("strong",null,n(core)),t(" проектов ИИ в основе. Ещё у двух — отдельная функция."," projects, AI is central. In two, it powers a feature.")),
      note(t("Нажми на номер, чтобы открыть описание.","Pick a rank to see the project.")),
      actions(out(url("a"),t("Весь Топ","Full ranking")))),
      vis(h("div",{className:"yr-grid",role:"group","aria-label":t("Первые 20 мест","First 20 projects")},
        ...leaders.map((v,i)=>h("button",{key:v.name,className:v.role==="primary"?"":"yr-extra",title:v.name,"aria-pressed":i===option,
          "aria-label":"#"+(i+1)+" "+v.name,"data-opt":i,onClick:()=>setOption(i)},
          icon("github:"+v.name,27,"currentColor"),h("span",null,String(i+1).padStart(2,"0"))))),
        h("div",{className:"yr-repo","aria-live":"polite",key:who.name},
          h("small",null,"#"+(option+1)+"  ·  "+who.lang+"  ·  "+stars(who.stars)),
          h("h3",null,h("a",{href:ref(who.name)},who.name+" ↗")),
          prose(ru?who.ru:who.en))));
  }
  if(slug==="roles"){
    const values=[g.primary,g.extra,g.unspecified,g.decided-g.ai];
    const names=[t("Основа проекта","Core purpose"),t("Отдельная функция","Extra feature"),t("Роль не уточнена","Unspecified role"),t("Без ИИ","No AI")];
    const roles=["primary","auxiliary","ai-only","other"];
    let acc=0;
    const ends=values.map(v=>Math.round((acc+=v)*400/g.decided));
    const cells=Array.from({length:400},(_,i)=>{
      const role=ends.findIndex(bound=>i<bound);
      return h("rect",{key:i,x:i%25*12,y:Math.floor(i/25)*12,width:9.6,height:9.6,
        "data-role":roles[role],fill:roleColors[role],style:{animationDelay:((i%25)*14+Math.floor(i/25)*10)+"ms"}});
    });
    return scene(part(label(t("Роль ИИ","AI in the product")),title(t("В основе или как функция?","Core purpose or extra feature?")),
      big(100*g.ai/g.decided,"%",2),
      prose(t("проектов связаны с ИИ."," of projects involve AI.")),
      samples(),note(n(g.ai)+t(" из "," of ")+n(g.decided)+t(" оценённых. На проверке ещё "," classified. Pending review — ")+n(g.total-g.decided)+"."),
      out(url(group)+"&classification=ai",t("Посмотреть AI-проекты","Explore AI projects"))),
      vis(h("svg",{className:"yr-waffle",key:group,viewBox:"0 0 298 190",shapeRendering:"crispEdges","aria-hidden":true},...cells),
        h("div",{className:"yr-legend","aria-live":"polite"},...values.map((v,i)=>h("a",{key:i,"data-role":roles[i],href:url(group)+"&role="+roles[i]},
          h("i",{style:{backgroundColor:roleColors[i]}}),h("span",null,names[i]),h("span",null,n(v)),h("b",null,pct(v,g.decided)))))));
  }
  if(slug==="code"){
    const rows=languages[group].filter(([key])=>key!=="—").slice(0,8);
    const v=Number(rows[0]![1])+Number(rows[1]![1]);
    return scene(part(label(t("Основной язык GitHub","GitHub primary language")),title(t("Python и TypeScript","Python and TypeScript")),
      big(v*100/g.total,"%",2),
      prose(t("У ","For ")+n(v)+t(" из "," of ")+n(g.total)+t(" проектов один из этих языков — основной."," projects, one of these is the main language.")),
      samples(),note([
        t("Rust обошёл JavaScript всего на 54 проекта.","Rust edges out JavaScript by just 54 projects."),
        t("Здесь JavaScript впереди Rust на 15 проектов.","Here JavaScript leads Rust by 15 projects."),
        t("Go опередил JavaScript на 10 проектов.","Go beats JavaScript by 10 projects.")][option]!)),
      vis(h("div",{className:"yr-ranks",key:group,"aria-live":"polite"},...rows.map(([name,total],i)=>{
        const id=String(name), amount=Number(total);
        return h("a",{key:id,href:url(group)+"&language="+encodeURIComponent(id),style:{animationDelay:i*38+"ms"}},
          h("span",null,id),h("b",null,n(amount)),h("small",null,pct(amount,g.total)),
          h("i",null,h("span",{style:{backgroundColor:codeColors[id],width:amount*100/Number(rows[0]![1])+"%",animationDelay:i*48+"ms"}})));
      })),note(t("Доли от всех проектов, включая те, где язык не указан.","Shares include projects with no listed language."))));
  }
  if(slug==="crowded") {
    const rows=areas.filter(x=>x.key!=="unclassified").sort((x,y)=>y[group]-x[group]).slice(0,5);
    const agents=rows.find(x=>x.key==="agents")!;
    return scene(part(label(t("Карта задач","Task map")),title(t("Где уже тесно?","Where is it crowded?")),
      big(agents[group]),
      prose([
        t("проектов с ИИ-агентами. У командной строки на 102 больше."," projects involve AI agents. Command-line tools lead by 102."),
        t("проекта с ИИ-агентами. Почти четыре из десяти в Топе."," projects involve AI agents. Almost four in ten in the Top list."),
        t("проекта работают с ИИ-агентами. У командной строки на 608 проектов больше."," projects involve AI agents. Command-line tools lead by 608 projects.")][option]!),
      samples(),note(t("Один проект может попасть в несколько категорий.","A project can appear in several categories.")),
      out("/ecosystem?group="+group,t("Вся карта","Full map"))),
      vis(h("div",{key:group,className:"yr-city","aria-live":"polite"},...rows.map((entry,i)=>{
        const slots=Math.max(1,Math.round(20*entry[group]/rows[0]![group]));
        return h("a",{key:entry.key,href:zone(entry.key,group)},
          h("span",null,ru?entry.ru:entry.en),h("b",null,n(entry[group])),
          h("div",{"aria-hidden":true},...Array.from({length:20},(_,j)=>h("i",{key:j,style:{
            color:j<slots?fieldColors[i]:"#2b3135",animationDelay:(35*i+j*20)+"ms"}},
            icon("field:"+(i*20+j),20,"currentColor")))));
      })), note(t("Нажми на строку, чтобы увидеть проекты.","Pick a row to see the projects."))));
  }
  if(slug==="rare"){
    const small=areas.filter(x=>x.key!=="unclassified").sort((a,b)=>a.all-b.all).slice(0,4);
    const total=areas.find(x=>x.key==="notes")!.all;
    const count=facts.notes.learning;
    const list="/bridges?group=all&left=notes&right=learning&automatic=true";
    const more=option===1&&!report;
    const switchView=h("button",{key:"switch",className:"yr-question yr-switch",type:"button","data-opt":more?0:1,
      onClick:()=>setOption(more?0:1)},more?t("← К семи проектам","← Back to the seven"):t("Другие редкие задачи →","More rare tasks →"));
    const fields=h("div",{className:"yr-sparse"},...small.map((entry,i)=>h("a",{href:zone(entry.key),key:entry.key},
      icon(entry.key,32,fieldColors[i]),h("span",null,ru?entry.ru:entry.en),h("b",null,n(entry.all)))));
    if(more) return scene(part(label(t("Карта задач","Task map")),
      title(t("Четыре самые редкие задачи","The four least common tasks")),
      prose(t("Из 27 категорий на карте в этих четырёх меньше всего проектов. Выбери строку, чтобы посмотреть примеры.",
        "Of the 27 categories on the map, these four have the fewest projects. Pick one to see examples.")),
      note(t("Число проектов в каталоге не показывает спрос.","Project counts alone do not measure demand.")),switchView),vis(fields));
    return scene(part(label(t("Редкая ниша · Заметки","A small niche · Notes")),
      title(t("Что пропустишь, если смотреть только Топ?","What would you miss in the Top list alone?")),
      big(count,t(" из "," of ")+n(total)),
      prose(t("проектов с меткой «Заметки» получили ещё и метку «Обучение». "," projects tagged for note-taking also carry the learning tag. "),
        h("strong",null,t("Все семь нашлись только в Radar.","All seven are exclusive to Radar."))),
      actions(out(list,t("Все семь проектов","See all seven"))),report?null:switchView),
      vis(h("div",{className:"yr-pages yr-sheets","aria-hidden":true},...Array.from({length:total},(_,i)=>
          h("i",{key:i,className:i<count?"lit":"",style:{animationDelay:(i%16)*22+"ms"}}))),
        h("div",{className:"yr-example"},
          h("a",{href:ref(facts.learningExample)},facts.learningExample.split("/")[1]+" ↗"),
          prose(t("Например, этот плагин добавляет в SiYuan таймер и карточки для повторения.",
            "For example, this SiYuan plugin adds a timer and flashcards."))),
        note(t("Один листок — один проект. Метки присвоила модель. Число проектов не измеряет спрос.","One sheet per project. A model assigned the tags. Project counts do not measure demand.")),
        report?h("div",{className:"yr-more-fields"},h("h3",null,t("Четыре самые редкие задачи","The four least common tasks")),fields):null));
  }
  if(slug==="surprise"){
    const count=(lang:string)=>Number(languages.a.find(([key])=>key===lang)![1]);
    const missing=count("—"),goCount=count("Go");
    const example=leaders[4]!;
    const bars=[
      [t("Язык не указан","No primary language"),missing,"#a9c8ff"],
      ["Go",goCount,"#74e6d9"]
    ] as const;
    return scene(part(fact(1),
      title(t("В Топ-5 попала инструкция для ИИ","A guide for AI made the top five")),
      big(example.stars," ★"),
      prose(t("у проекта с правилами для Claude Code. Одно из них — менять только те строки, которых касается задача.",
        " for a set of Claude Code instructions. One rule says to change only the lines the task requires.")),
      actions(out("/statistics/2026?group=a",t("Все языки Топа","Top languages")))),
      vis(h("div",{className:"yr-comparison"},...bars.map(([name,value,color],i)=>
        h("div",{className:"yr-bar",key:name},h("span",null,name),h("b",{style:{color}},n(value)),
          h("i",{"aria-hidden":true},h("span",{style:{backgroundColor:color,width:value*100/missing+"%",animationDelay:i*110+"ms"}}))))),
        note(t("В Топе "+n(groups.a.total)+" проектов. Разница между группами — "+n(missing-goCount)+".",
          "The Top list has "+n(groups.a.total)+" projects. The gap is "+n(missing-goCount)+".")),
        h("div",{className:"yr-example yr-file-example"},
          h("div",{"aria-hidden":true,className:"yr-file"},h("i"),h("i"),h("i")),
          h("div",null,h("a",{href:ref(example.name)},t("№ 5 в Топе · CLAUDE.md ↗","#5 in the Top list · CLAUDE.md ↗")),
            prose(t("GitHub не указал основной язык этого проекта. По этому полю нельзя судить, есть ли в нём код.",
              "GitHub lists no primary language for this project. That field alone cannot tell you whether it contains code."))))));
  }
  if(slug==="together"){
    const [cl,cx,joint]=(option?readme.mention:readme.support) as [number,number,number];
    return scene(part(fact(2),title(t("Claude Code или Codex?","Claude Code or Codex?")),
      big(joint),
      prose(option?t("авторских README упоминают оба инструмента. Это может быть сравнение или инструкция по переходу."," author READMEs mention both tools. A comparison or migration guide can mention both."):
        t("проектов заявляют поддержку обоих. Из каждых десяти проектов с поддержкой Codex примерно семь работают ещё и с Claude Code."," projects advertise support for both. About seven in ten projects that support Codex also support Claude Code.")),
      tabs([t("Поддержка","Support"),t("Упоминания","Mentions")],t("Как считать","Count by")),
      note(t("По 10 243 README. Чем писали код, мы не знаем.","Based on 10,243 READMEs. We cannot tell which tools wrote the code.")),
      !option?out(url("all")+"&support=both",t("Открыть подборку","Browse projects")):null),
      vis(h("div",{className:"yr-pair",key:option},
          ...[cl-joint,joint,cx-joint].map((v,i)=>h("div",{key:i},
            h("small",null,[t("Только Claude Code","Claude Code only"),t("Оба","Both"),t("Только Codex","Codex only")][i]),
            h("strong",null,n(v))))),
        h("div",{className:"yr-totals"},h("b",null,"Claude Code · "+n(cl)),h("b",null,"Codex · "+n(cx))),
        note(pct(joint,cx)+t(" от числа проектов в группе Codex. Размеры фигур условны."," of the Codex group. Shapes are illustrative."))));
  }
  const again=h("button",{className:"w26-text",onClick:()=>go(0)},t("С начала","Restart")," ↺");
  const how=part(label(t("Методика","Method")),title(t("Что мы считали","What we counted")),
    prose(t("Топ — 5 555 публичных репозиториев без форков, созданных с 1 января по 16 декабря 2026 года, от 826 звёзд. В Radar — столько же проектов разных лет и разной популярности.","Top ranks 5,555 public non-forks created Jan 1 to Dec 16, 2026, from 826 stars. Radar samples as many projects across ages and star counts.")),
    note(t("В обоих списках 817 общих ID. При прочих равных в Radar отдавали предпочтение участникам Топа. Эти списки не представляют весь GitHub.","817 IDs appear in both. Radar favored Top projects on ties. The lists do not represent all of GitHub.")),
    note(t("Раньше из списков исключили 20 пустых, шаблонных или переехавших репозиториев. Из 10 293 проектов в каталоге 29 ждут решения. Роли ИИ определены по материалам проектов, часть спорных случаев проверена вручную. Точность всего среза неизвестна.","20 empty, template or relocated repositories were excluded earlier. Of the 10,293 included projects, 29 await a decision. AI roles come from project documentation with selected manual checks. Overall accuracy is unknown.")),
    note(t("Метки задач пересекаются. Число проектов характеризует выборку. Для оценки спроса и конкуренции нужны другие данные.","Task labels overlap. Project counts describe this sample. Estimating demand and competition requires other data.")),
    actions(out("/statistics/2026",t("Статистика и JSON","Statistics & JSON")),out("/wrapped/2026/report/start",t("Архив за 12.12","Dec 12 archive"))),
    !report?h("button",{className:"w26-primary",onClick:()=>setOption(0)},t("К карточке","Show card")," →"):null);
  return h(Poster, { ru, facts, onUnavailable, option, setOption, report, how, again, catalog: out("/", cat),
    quiz: report ? null : h(QuizResult, { facts, ru, choices, go, resetQuiz }) });
}
