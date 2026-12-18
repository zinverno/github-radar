export const annual = [
  ["edition", "Обзор", "Overview", "#c3fb62"],
  ["twenty", "Первые 20", "The first 20", "#ffb252"],
  ["hundred", "Из ста проектов", "Out of 100", "#a9c8ff"],
  ["roles", "Роль ИИ", "The role of AI", "#bfa1ff"],
  ["code", "Языки", "Languages", "#74e6d9"],
  ["crowded", "Где тесно", "Crowded fields", "#ff91c9"],
  ["versus", "Игры или видео", "Games or video", "#ffbd72"],
  ["rare", "За пределами Топа", "Beyond the Top list", "#c3fb62"],
  ["surprise", "Инструкция в Топ-5", "A guide in the top five", "#a9c8ff"],
  ["together", "Два помощника", "Two assistants", "#ffb365"],
  ["guess", "Угадай по звёздам", "Guess the stars", "#ff99cb"],
  ["oddities", "Пять странных находок", "Five odd finds", "#ffb252"],
  ["card", "Карточка и методика", "Share & method", "#c3fb62"],
] as const;

export const quizSlugs = ["hundred","versus","guess"] as const;
export type QuizSlug = typeof quizSlugs[number];
export const quizIndices = quizSlugs.map(slug=>annual.findIndex(([id])=>id===slug));
export function isQuiz(id:string):id is QuizSlug {
  return quizSlugs.some(slug=>slug===id);
}
