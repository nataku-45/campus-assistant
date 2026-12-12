import assert from 'node:assert/strict';
import { test } from 'node:test';
import { loadGraph, roomByKey } from '../src/lib/campus-map.ts';

const graph = await loadGraph();
function route(a, b) {
  return graph.route(roomByKey.get(a), roomByKey.get(b));
}
const text = steps => steps.flatMap(step => step.instructions).join(' ');

test('a same-floor classroom route names its entrance and destination only', () => {
  const steps = route('av-2-1-enter', 'av-2101');
  assert.deepEqual(steps.map(s => s.plan), ['AV-1_2-1']);
  assert.match(text(steps), /Вход в корпус 2.*АВ-2101/);
  assert.doesNotMatch(text(steps), /лестниц|лифт|поверните/i);
});

test('stairs follow the real sequence of floors in both directions', () => {
  const up = route('a-0-enter', 'a-302');
  assert.deepEqual(up.map(s => s.plan), ['A-0', 'A-1', 'A-2', 'A-3']);
  assert.match(text(up), /Вход в корпус А.*Основная лестница.*А-302/);
  const down = route('a-302', 'a-0-enter');
  for (let i = 0; i < 3; i++) {
    assert.ok(text([up[i]]).includes(`Поднимитесь на ${i + 1}-й этаж`));
    assert.ok(text([down[i]]).includes(`Спуститесь на ${2 - i}-й этаж`));
  }
  assert.doesNotMatch(text(down), /Поднимитесь/);
});

test('the lift bridge is distinct from a stair even on single-point plans', () => {
  const steps = route('pk-main-1-lift-1', 'pk-main-2-lift-1');
  assert.match(text(steps), /Лифт\. Поднимитесь на 2-й этаж/);
  assert.doesNotMatch(text(steps), /лестниц|по линии/i);
});

test('a crossing can join unequal floors without implying a staircase', () => {
  const steps = route('b-3-crossing', 'a-2-crossing-b');
  assert.match(text(steps), /по переходу.*Корпус А, 2-й этаж/);
  assert.doesNotMatch(text(steps), /Спуститесь|лестниц/i);
});

test('territory aliases identify the building entrance in either direction', () => {
  assert.match(text(route('bs-territory-street-a', 'a-0-enter')), /Войдите в здание/);
  assert.match(text(route('a-0-enter', 'bs-territory-street-a')), /Выйдите из корпуса/);
});

test('identical and disconnected endpoints do not produce walking instructions', () => {
  assert.match(text(route('a-302', 'a-302')), /совпадают/);
  assert.deepEqual(route('a-0-enter', 'PK-main-1-entrance'), []);
});
