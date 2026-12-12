import assert from "node:assert/strict";
import { test } from "node:test";
import { buildDay, checkSlot, eventItem, savedSessions } from "../src/lib/dayPlan.ts";

const time = clock => "2026-12-17T" + clock + ":00+03:00";
const lesson = (subject, start, end) => ({ subject, id:subject, start_at:time(start), end_at:time(end) });
const event = (id, start, end, duration) => ({
  event:{title:id}, occurrence:{id,start_at:time(start),end_at:end ? time(end) : null},
  estimated_end:!end, assumed_duration_minutes:duration,
});
const lessons = [lesson("physics","13:00","14:30"),lesson("math","09:00","10:30")];
const options = [event("film","11:00","12:30"),event("quiz","10:45","11:45"),
  event("after","18:00",null,120), event("collision","13:50","14:20")];

test("day plan sorts sessions and keeps each id only once", () => {
  const plan = buildDay(lessons, options, ["after","quiz","after"]);
  assert.deepEqual(plan.rows.map(r => r.id), ["math","quiz","physics","after"]);
  assert.deepEqual(plan.available.map(r => r.id), ["film","collision"]);
  assert.match(checkSlot(plan.available[0], plan.rows), /quiz/);
  assert.equal(checkSlot(plan.available[0], buildDay(lessons,options,["after"]).rows), "");
});

test("a changed timetable cannot silently restore a conflicting choice", () => {
  const plan = buildDay(lessons, options, ["collision","removed","quiz","film"]);
  assert.deepEqual(plan.missing, ["collision","removed","film"]);
  assert.equal(plan.rows.length,3);
});

test("server estimate sets the boundary and adjacent events fit", () => {
  const rows = [eventItem(event("estimated","18:00",null,75))];
  assert.match(checkSlot(eventItem(event("early","19:14","20:00")),rows), /estimated/);
  assert.equal(checkSlot(eventItem(event("ok","19:15","20:00")),rows),"");
});

test("an invalid estimate never implies a free slot", () => {
  for (const duration of [undefined,0,-12]) {
    assert.ok(checkSlot(eventItem(event("unknown","18:00",null,duration)),[]));
  }
});

test("saved sessions survive leaving the feed but never restore cancelled or rescheduled items", () => {
  const published = { status:"published", title:"quiz", occurrences:[options[1].occurrence] };
  const chosen = new Set(["quiz"]);
  const restored = savedSessions([published], chosen, "2026-12-17");
  assert.equal(buildDay(lessons, [], ["quiz"], restored).rows.length, 3);
  assert.equal(buildDay(lessons, [], [], restored).available.length, 0);
  assert.deepEqual(savedSessions([{...published,status:"cancelled"}], chosen, "2026-12-17"), []);
  assert.deepEqual(savedSessions([published], chosen, "2026-12-18"), []);
});
