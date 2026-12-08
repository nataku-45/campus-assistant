import type { PlannerScope, PlannerTiming } from "../api/planner";
import type { Day } from "./date";

export type CalendarDayContext = { calendarDay: Day; setCalendarDay: (day: Day) => void };
export type ChatPeriod = "calendar" | "selected_day" | "next_week" | "today" | "tomorrow" | "custom";

// The planner API accepts a topic, not a transcript. Extract a small set of supported
// schedule preferences locally; do not turn words such as «история Москвы» into location filters.
export function parsePlannerMessage(text: string, defaults: { timing: PlannerTiming; scope: PlannerScope; period: ChatPeriod }, previousTopic = "") {
  let { timing, scope, period } = defaults;
  let topic = text.trim().replace(/[?!.,;:]+$/u, "");
  const followUp = /^а\s+/iu.test(topic);
  const consume = (pattern: string, apply: () => void) => {
    topic = topic.replace(new RegExp(`(^|[\\s,;:])(?:${pattern})(?=$|[\\s,;:.!?])`, "iu"), (_, gap: string) => {
      apply(); return gap;
    });
  };
  consume("(?:на |в )?следующ(?:ей|ую) недел(?:е|ю)", () => { period = "next_week"; });
  consume("(?:на |в )?выбранн(?:ой|ую) недел(?:е|ю)", () => { period = "calendar"; });
  consume("(?:на )?завтра", () => { period = "tomorrow"; });
  consume("(?:на )?сегодня", () => { period = "today"; });
  consume("после (?:последней пары|пар|занятий)", () => { timing = "after_classes"; });
  consume("(?:(?:в |во )?(?:окне|окнах|окна|окно) )?между (?:парами|занятиями)|в (?:свободное )?окно", () => { timing = "window"; });
  consume("(?:в )?(?:дни|день) без (?:пар|занятий)", () => { timing = "free_day"; });
  consume("в кампусе|в мосполитехе", () => { scope = "campus"; });
  consume("в москве|в городе", () => { scope = "city"; });
  // Repeating introductions: «А можешь, пожалуйста, подобрать мероприятия по теме кино?».
  const intro = /^(?:а|можешь|можно|пожалуйста|мне|покажи|подбери|порекомендуй|посоветуй|найди|подобрать|найти|предложи|хочу|куда сходить|что (?:есть|проходит|посетить|посмотреть)|какие есть|какие|есть ли|сходить на|мероприятия|события|варианты|по теме|на тему|про)(?=$|[\s,:;])/iu;
  let before: string;
  do { before = topic; topic = topic.replace(/^[\s,:;]+/u, "").replace(intro, "").trim(); } while (before !== topic);
  topic = topic.replace(/^(?:есть|будут)(?=$|\s)/iu, "").replace(/^[\s,:;]+|[\s,:;]+$/gu, "").replace(/\s+/gu, " ");
  if (!topic && followUp) topic = previousTopic;
  return { query: topic, timing, scope, period };
}
