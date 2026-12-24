import { describe, expect, it } from 'vitest';
import { addDaysIso } from './predict';
import { regularityNotes } from './regularity';

/** Period starts with the given cycle lengths, from 1 Jan 2026. */
const starts = (lengths: number[]) => lengths.reduce((acc, n) => [...acc, addDaysIso(acc.at(-1)!, n)], ['2026-01-01']);

describe('regularityNotes', () => {
  it('says nothing for usual cycles or too few of them', () => {
    const usual = starts([28, 30, 27, 29]);
    expect(regularityNotes(usual, addDaysIso(usual.at(-1)!, 10))).toEqual([]);
    const few = starts([45, 46]);
    expect(regularityNotes(few, addDaysIso(few.at(-1)!, 10))).toEqual([]);
  });

  it('notes cycles that are usually short or long', () => {
    const short = starts([21, 22, 21]);
    expect(regularityNotes(short, addDaysIso(short.at(-1)!, 5)).map((n) => n.kind)).toEqual(['short']);
    const long = starts([42, 44, 45]);
    expect(regularityNotes(long, addDaysIso(long.at(-1)!, 5)).map((n) => n.kind)).toEqual(['long']);
  });

  it('notes a wide spread between the shortest and longest cycle', () => {
    const uneven = starts([26, 37, 28]);
    const notes = regularityNotes(uneven, addDaysIso(uneven.at(-1)!, 5));
    expect(notes.map((n) => n.kind)).toEqual(['spread']);
    expect(notes[0].text).toContain('from 26 to 37 days');
  });

  it('leaves out gaps that look like a missed log, but mentions a long time since the last period', () => {
    const missed = starts([28, 29, 120, 28]);
    expect(regularityNotes(missed, addDaysIso(missed.at(-1)!, 5))).toEqual([]);
    const quiet = starts([28, 29, 28]);
    expect(regularityNotes(quiet, addDaysIso(quiet.at(-1)!, 95)).map((n) => n.kind)).toEqual(['gap']);
  });
});
