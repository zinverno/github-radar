// Only deterministic API explanations pass through this translator. Unknown
// formats stay verbatim so an upstream change cannot silently change meaning.
const reasons: Record<string, string> = {
  "Fewer than two snapshots; not enough history to classify.": "Меньше двух снимков. Для определения тренда нужна история наблюдений.",
  "No contributor observation history; activity cannot be measured.": "Нет истории наблюдений за участниками. Активность оценить нельзя.",
  "Score is high but relies on non-contribution signals; no observed contribution delta.": "Оценка высока за счёт других сигналов. Изменение числа вкладов не измерено.",
  "Long observation history or high lifetime cumulative output; not rising fast enough to be emerging.": "Долгая история наблюдений или большой суммарный вклад. Темп роста ниже порога.",
  "Association history exists but no recent positive contribution movement was observed.": "Связи зафиксированы, но недавний рост числа вкладов не наблюдался.",
};

export function explainRu(value: string) {
  if (Object.hasOwn(reasons, value)) return reasons[value];
  const localized = value.replace(/(\d)\.(?=\d)/g, "$1,")
    .replace(/over (\S+) observed days \(requested (\d+) days; (complete|partial) coverage\)/,
      (_, span, days, coverage) => `за ${span} дн. наблюдений (запрос за ${days} дн., ${coverage === "complete" ? "полный" : "частичный"} охват)`)
    .replace(/unavailable for requested (\d+) days/, "недоступны за запрошенные $1 дн.")
    .replace(/^Star growth of (\S+) (.+) is at or above (\S+)\.$/, "Изменение числа звёзд $1 $2. Достигнут или превышен порог $3.")
    .replace(/^Star growth of (\S+) (.+) is at or below (\S+)\.$/, "Изменение числа звёзд $1 $2. Значение не выше порога $3.")
    .replace(/^Star growth of (\S+) (.+) between (\S+) and (\S+)\.$/, "Изменение числа звёзд $1 $2. Значение между $3 и $4.")
    .replace(/^No recent push activity \(recency (\S+), below (\S+)\)\. Star observations /,
      "Давно не было отправок изменений (оценка давности $1 ниже порога $2). Наблюдения за звёздами ")
    .replace("Star growth percentage unavailable (missing or zero baseline); steady is the classification fallback, not measured zero growth. Star observations ",
      "Нет начального значения или оно равно нулю. Процент роста недоступен. Стабильный тренд указан по умолчанию и не означает нулевой рост. Наблюдения за звёздами ")
    .replace(/^Confidence (\S+) is below (\S+); history is too thin to label\.$/, "Уверенность $1 ниже порога $2. Истории недостаточно для классификации.")
    .replace(/^Score (\S+) at\/above (\S+) with (\d+) evidence points; activity is increasing\.$/, "Оценка $1 достигла порога $2 или выше. Подтверждений — $3. Активность растёт.")
    .replace(/^Observed contribution activity \(score (\S+)\) without meeting the emerging criteria\.$/, "Есть данные об участии (оценка $1). Критерии роста не выполнены.");
  return /[a-z]/i.test(localized) ? value : localized;
}
