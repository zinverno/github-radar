import { createElement as h, Fragment, type ReactNode } from "react";
import { maskPath } from "../../lib/identicon";
import { Signal } from "../Chapters";
import type { Edition } from "./edition";
import { quizIndices, quizSlugs, type QuizSlug } from "./contents";

// Values are counts at the catalog cut. Only first picks in story mode are scored.
const perHundred=(count:number,total:number)=>Math.round(100*count/total);
function questions(facts: Edition) {
  const { a: top, b: radar } = facts.groups;
  const games = facts.areas.find(x => x.key === "games")!;
  const video = facts.areas.find(x => x.key === "video")!;
  const prompt = facts.leaders.find(x => x.name.endsWith("/ponytail"))!;
  const notesStars = facts.notebooks.reduce((sum, item) => sum + item.stars, 0);
  return {
    hundred: {
      values: [perHundred(radar.primary, radar.decided), perHundred(top.primary, top.decided), perHundred(top.ai, top.decided)] as const,
      correct: 2,
    },
    versus: { values: [games.a, video.a], correct: games.a > video.a ? 1 : 2, games, video },
    guess: { values: [prompt.stars, notesStars], correct: prompt.stars > notesStars ? 1 : 2, prompt, notesStars },
  };
}

type Answers=Readonly<Record<number,number>>;
function quizScore(facts:Edition, choices:Answers) {
  const quiz = questions(facts);
  const picks=quizIndices.map(i=>choices[i]??0);
  const hits=picks.map((v,i)=>v===quiz[quizSlugs[i]!].correct);
  return {picks,hits,total:hits.filter(Boolean).length,missing:picks.indexOf(0)};
}

// A separate silhouette and moving detail keep the icons legible at small sizes.
const sprites={
  games:["M3 2h4v1h4V2h4v1h1v2h1v3h1v4h-1v1h-3v-1h-1v-2H5v2H4v1H1v-1H0V8h1V5h1V3h1z",
         "M4 4h1v1h1v1H5v1H4V6H3V5h1zM7 8h4v1H7z","M12 6h2v2h-2zM14 4h2v2h-2z"],
  video:["M1 1h16v1h1v10h-1v1H1v-1H0V2h1z",
         "M2 3h14v8H2zM2 1h2v1H2zM6 1h2v1H6zM10 1h2v1h-2zM14 1h2v1h-2zM2 12h2v1H2zM6 12h2v1H6zM10 12h2v1h-2zM14 12h2v1h-2z",
         "M7 4h1v1h2v1h2v2h-2v1H8v1H7z"],
  prompt:["M0 2h18v11H0z","M1 4h16v8H1zM1 3h1v1H1zM3 3h1v1H3zM5 3h1v1H5z",
          "M3 5h1v1h1v1h1v2H5v1H4v1H3V9h1V7H3zM8 10h6v1H8z"],
  books:["M2 2h6v1h1v1h1V3h1V2h6v1h1v9h-7v1H7v-1H0V3h2z",
         "M2 4h5v1H2zM2 6h5v1H2zM2 8h3v1H2zM8 5h2v7H8zM11 8h5v1h-5zM11 10h4v1h-4z",
         "M12 1h3v6h-1V6h-1v1h-1z"],
} as const;
function quizIcon(id:keyof typeof sprites) {
  const [base,cutout,detail]=sprites[id];
  return h("svg",{viewBox:"0 0 18 14",className:"yr-glyph yr-"+id,shapeRendering:"crispEdges","aria-hidden":true},
    h("path",{d:base,fill:"currentColor"}),h("path",{d:cutout,fill:"#14191d"}),
    h("path",{d:detail,fill:id==="books"||id==="games"?"#ff799e":"#fff7dd",className:"yr-detail"}));
}
function quizGrid(value:number) {
  const rows=(to:number)=>Array.from({length:10},(_,i)=>"1".repeat(Math.max(0,Math.min(10,to-10*i))));
  return h("svg",{viewBox:"0 0 10 10",className:"yr-mini-grid","aria-hidden":true},
    h("path",{d:maskPath(rows(100)),fill:"currentColor",opacity:.18}),
    h("path",{d:maskPath(rows(value)),fill:"currentColor"}),
    h("path",{d:Array.from({length:9},(_,i)=>"M"+(i+1)+" 0v10M0 "+(i+1)+"h10").join(""),stroke:"#191e22",strokeWidth:.22}));
}

type QuizProps={facts:Edition;slug:QuizSlug;ru:boolean;report:boolean;option:number;setOption:(v:number)=>void;go:(index:number)=>void};
export function Quiz({facts,slug,ru,report,option,setOption,go}:QuizProps) {
  const t=(r:string,e:string)=>ru?r:e;
  const n=(v:number)=>v.toLocaleString(ru?"ru":"en");
  const quiz = questions(facts);
  const { values, correct } = quiz[slug];
  const topGroup = facts.groups.a;
  const [radarCore, topCore, topAny] = quiz.hundred.values;
  const { games: gameField, video: videoField } = quiz.versus;
  const { prompt: promptRepo, notesStars } = quiz.guess;
  const position=quizSlugs.indexOf(slug);
  const chosen=report?0:option,open=report||chosen>0;
  const precise=chosen===correct;
  const first=slug==="hundred",duel=slug==="versus";
  const label=t("Вопрос ","Question ")+(position+1)+" / "+quizSlugs.length;
  const head=first?t("А если взять весь Топ?","What about the full Top list?"):
    duel?t("Игры или видео?","Games or video?"):t("У кого больше звёзд?","Who has more stars?");
  const lead=first?t("Примерно у скольких из ста оценённых проектов ИИ в основе?","Of 100 classified projects, about how many have AI at their core?"):
    duel?t("Какая из этих двух категорий чаще встречается в Топе 2026?","Which category appears more often in the Top 2026 list?"):
    t("Один промпт для кода против двух приложений для заметок. Звёзды Joplin и Memos сложим.","One coding prompt against two note apps. Add the stars of Joplin and Memos together.");
  const answer=first?n(topCore)+t(" из 100"," out of 100"):
    duel?t("Видео","Video"):t("Промпт","The prompt");
  const labels=first?values.map(n):duel?[t("Игры","Games"),t("Видео","Video")]:[t("Промпт","Prompt"),"Joplin + Memos"];
  const icons=first?values.map(quizGrid):duel?[quizIcon("games"),quizIcon("video")]:[quizIcon("prompt"),quizIcon("books")];
  const explain=():ReactNode=>{
    if(first){
      const detail=chosen===1?t(radarCore+" из ста — результат Radar. ",radarCore+" out of 100 is the Radar figure. "):
        t("С учётом любой роли ИИ получится "+topAny+" из ста. ","Counting any AI role gives "+topAny+" out of 100. ");
      return t("В Топе ИИ в основе у "+n(topGroup.primary)+" из "+n(topGroup.decided)+" оценённых проектов. ",
        "AI is central to "+n(topGroup.primary)+" of the "+n(topGroup.decided)+" classified Top projects. ")+detail;
    }
    if(duel)return t("В Топе видео впереди на "+n(videoField.a-gameField.a)+". В Radar всё наоборот — "+n(gameField.b)+" игры против "+n(videoField.b)+" видеопроектов.",
      "Video leads by "+n(videoField.a-gameField.a)+" in the Top list. Radar flips the result with "+n(gameField.b)+" games and "+n(videoField.b)+" video projects.");
    return h(Fragment,null,t("У ponytail на ","ponytail has "),h("strong",null,n(promptRepo.stars-notesStars)+" ★"),
      t(" больше, чем у обоих приложений вместе."," more than both apps combined."));
  };
  const status=report?answer:precise?t("Точно! ","Correct! ")+answer:t("Верный ответ — ","The answer is ")+(first?answer:answer.toLowerCase());
  const next=()=>go(quizIndices[position]!+1);
  return h(Fragment,null,
    h("div",{className:"yr-copy yr-ask"},
      h("div",{className:"w26-label"},h("span",{"aria-hidden":true}),first?t("Топ 2026 · Роль ИИ","Top 2026 · AI roles"):duel?t("Топ 2026 · Ниши","Top 2026 · Fields"):t("Любопытный факт 03 / 03","Did you know 03 / 03")),
      h("h2",null,head),h("p",null,lead),
      h("div",{className:"yr-feedback",role:"status","aria-live":"polite","aria-atomic":true},
        open?h("div",{className:"yr-reply"},h("h3",null,status),h("p",null,explain())):null),
      report?null:h("button",{className:"w26-text yr-pass",onClick:next},open?t("Продолжить","Continue"):t("Пропустить","Skip")," →")),
    h("div",{className:"yr-vis yr-game"},
      report?null:h("div",{className:"yr-host"+(open?(precise?" yr-hop":" yr-tilt"):""),key:open?"played":"ask"},
        h(Signal),h("span",null,label),h("span",{className:"yr-trail","aria-hidden":true},...quizSlugs.map((id,i)=>h("i",{key:id,className:i===position?"active":""})))),
      h("div",{className:"yr-picks"+(first?" yr-three":""),role:"group","aria-label":lead},
        ...labels.map((text,i)=>{
          const win=open&&correct===i+1,picked=chosen===i+1;
          const state=win?" yr-win":picked?" yr-picked":"";
          const caption=win?t("✓ Верно","✓ Correct"):picked?t("Твой ответ","Your pick"):"";
          const body=[icons[i],h("b",{key:"text"},text),
            first?null:h("strong",{key:"count"},open?n(values[i]!)+(duel?"":" ★"):duel?"?":"? ★"),
            h("small",{key:"status"},caption)];
          const props={className:"yr-pick"+state,key:i};
          return report?h("div",props,...body):h("button",{...props,type:"button","data-opt":i+1,
            "aria-pressed":picked,"aria-disabled":open,onClick:()=>{if(!open)setOption(i+1)}},...body);
        })),
      slug==="guess"&&open?h(Fragment,null,
        h("div",{className:"yr-links"},...[promptRepo,...facts.notebooks].map(v=>h("a",{key:v.name,href:"https://github.com/"+v.name},v.name.split("/")[1]+" ↗"))),
        h("small",{className:"yr-note"},t("Срез на 16 декабря. Один человек мог поставить звезду обоим приложениям.","As of Dec 16. One person could have starred both apps."))):null));
}

export function QuizResult({facts,ru,choices,go,resetQuiz}:{facts:Edition;ru:boolean;choices:Answers;go:(i:number)=>void;resetQuiz:()=>void}) {
  const {picks,hits,total,missing}=quizScore(facts,choices);
  const t=(r:string,e:string)=>ru?r:e;
  const done=missing<0;
  const count=done?total:picks.filter(v=>v>0).length;
  const summary=done?t("Угадано ","Correct answers "):t("Ответов ","Answered ");
  const action=done?t("Сыграть ещё","Play again"):count?t("К пропущенному вопросу","Next unanswered question"):t("Сыграть","Play");
  return h("div",{className:"yr-result"},
    h("span",{className:"yr-marks","aria-hidden":true},...picks.map((v,i)=>h("i",{key:i,className:hits[i]?"hit":v?"miss":""}))),
    h("b",null,summary+count+t(" из "," of ")+picks.length),
    h("button",{className:"w26-text",onClick:()=>{if(done)resetQuiz();go(quizIndices[done?0:missing]!)}},action," →"));
}
