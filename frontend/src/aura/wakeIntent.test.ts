import { describe, expect, it } from 'vitest';
import { VoiceInteractionGate } from './wakeIntent';

describe('VoiceInteractionGate', () => {
  it('ignores ordinary conversation and incidental mentions', () => {
    const gate = new VoiceInteractionGate();

    expect(gate.process('Can you ask BayMax to help later?', 1)).toEqual({ kind: 'ignored' });
    expect(gate.process('BayMax is a name in this story', 2)).toEqual({ kind: 'ignored' });
    expect(gate.process('BayMax knows the answer?', 3)).toEqual({ kind: 'ignored' });
    expect(gate.state).toBe('passive_listening');
  });

  it('accepts direct addressing, but not a wake phrase embedded in conversation', () => {
    const gate = new VoiceInteractionGate();

    expect(gate.process('Hey BayMax, what time is it?', 1)).toEqual({
      kind: 'command',
      text: 'what time is it?',
    });
    const passiveGate = new VoiceInteractionGate();
    expect(passiveGate.process('The phrase hey BayMax came up at work', 2)).toEqual({
      kind: 'ignored',
    });
  });

  it('starts the morning briefing only for a direct morning greeting', () => {
    const gate = new VoiceInteractionGate();

    expect(gate.process('Good Morning BayMax', 10)).toEqual({ kind: 'morning_briefing' });
    expect(gate.state).toBe('active_conversation');
  });

  it('supports configurable wake phrases and a standalone wake', () => {
    const gate = new VoiceInteractionGate(['Hello Assistant']);

    expect(gate.process('Hello Assistant', 1)).toEqual({ kind: 'wake' });
    expect(gate.process('Hello Assistant, tell me the weather', 3)).toEqual({
      kind: 'command',
      text: 'tell me the weather',
    });
    const passiveGate = new VoiceInteractionGate(['Hello Assistant']);
    expect(passiveGate.process('Assistant, tell me the weather', 2)).toEqual({
      kind: 'ignored',
    });
  });

  it('accepts follow-up turns during the active window and returns to passive after timeout', () => {
    const gate = new VoiceInteractionGate(undefined, 20_000);

    gate.process('BayMax, check my tasks', 1);
    expect(gate.process('What is due tomorrow?', 15_000)).toEqual({
      kind: 'command',
      text: 'what is due tomorrow?',
    });
    expect(gate.expire(35_001)).toBe('cooldown');
    expect(gate.expire(35_802)).toBe('passive_listening');
    expect(gate.process('And what about Friday?', 36_000)).toEqual({ kind: 'ignored' });
  });

  it('uses an available speaker signal as an additional filter, never as activation alone', () => {
    const gate = new VoiceInteractionGate();

    expect(gate.process('Check the weather', 1, 'primary')).toEqual({ kind: 'ignored' });
    expect(gate.process('BayMax, check the weather', 2, 'other')).toEqual({ kind: 'ignored' });
    expect(gate.process('BayMax, check the weather', 3, 'primary')).toEqual({
      kind: 'command',
      text: 'check the weather',
    });
  });
});
